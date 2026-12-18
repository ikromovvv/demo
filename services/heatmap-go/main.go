// Compute one heatmap from a selection line followed by stored position JSON.
package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"slices"
	"strconv"
)

const gridSize = 48
const maxInput = 16 << 20

type selection struct {
	SteamID string              `json:"steamid"`
	Side    string              `json:"side"`
	Teams   map[string][]string `json:"teams"`
}

type coordinate struct {
	x, y int32
}

type point struct {
	coordinate
	present, alive bool
}

// The outer decoder validates JSON. Retain only positions and whether they count.
func (p *point) UnmarshalJSON(data []byte) error {
	*p = point{}
	if bytes.Equal(data, []byte("null")) {
		return nil
	}
	if len(data) < 2 || data[0] != '[' || data[len(data)-1] != ']' {
		return errors.New("expected a position array")
	}
	fields := skipSpace(data[1 : len(data)-1])
	if len(fields) == 0 {
		return nil
	}
	var values [4]int64
	for i := range values {
		start := 0
		if len(fields) != 0 && fields[0] == '-' {
			start = 1
		}
		var value int64
		end := start
		for end < len(fields) {
			digit := fields[end] - '0'
			if digit > 9 {
				break
			}
			value = value*10 + int64(digit)
			end++
		}
		if end == start {
			return errors.New("position is missing an integer field")
		}
		// Long fields may overflow the running value. Reparse them with a range check.
		if end-start > 18 {
			var err error
			value, err = strconv.ParseInt(string(fields[:end]), 10, 64)
			if err != nil {
				return err
			}
		} else if start == 1 {
			value = -value
		}
		values[i] = value
		fields = skipSpace(fields[end:])
		if len(fields) != 0 && fields[0] == ',' {
			fields = skipSpace(fields[1:])
		} else if len(fields) != 0 || i < len(values)-1 {
			return errors.New("position is missing coordinates or health")
		}
	}
	const limit = 1 << 29
	x, y := values[0], values[1]
	if x < -limit || x > limit || y < -limit || y > limit {
		return errors.New("position coordinate out of range")
	}
	*p = point{coordinate: coordinate{int32(x), int32(y)}, present: true, alive: values[3] > 0}
	return nil
}

func skipSpace(data []byte) []byte {
	for len(data) != 0 && data[0] <= ' ' {
		data = data[1:]
	}
	return data
}

type heatmap struct {
	Grid    [gridSize][gridSize]int `json:"grid"`
	Bounds  [4]int                  `json:"bounds"`
	Samples int                     `json:"samples"`
}

type round struct {
	Players map[string][]point `json:"p"`
}

type accumulation struct {
	bounds   [4]int
	selected []coordinate
	seen     bool
}

func (a *accumulation) addRound(data round, number string, filter selection) {
	terrorists, hasRoster := filter.Teams[number]
	for player, track := range data.Players {
		side := "CT"
		if filter.Side != "all" && slices.Contains(terrorists, player) {
			side = "T"
		}
		selected := hasRoster && (filter.SteamID == "" || filter.SteamID == player) && (filter.Side == "all" || filter.Side == side)
		for _, point := range track {
			if !point.present {
				continue
			}
			x, y := int(point.x), int(point.y)
			if !a.seen {
				a.bounds = [4]int{x, y, x, y}
				a.seen = true
			}
			b := &a.bounds
			b[0], b[1] = min(b[0], x), min(b[1], y)
			b[2], b[3] = max(b[2], x), max(b[3], y)
			if selected && point.alive {
				a.selected = append(a.selected, point.coordinate)
			}
		}
	}
}

func (a *accumulation) heatmap() *heatmap {
	if !a.seen {
		return nil
	}
	result := &heatmap{Bounds: a.bounds, Samples: len(a.selected)}
	x0, y0, x1, y1 := a.bounds[0], a.bounds[1], a.bounds[2], a.bounds[3]
	width, height := max(x1-x0, 1), max(y1-y0, 1)
	for _, point := range a.selected {
		x, y := bin(int(point.x), x0, width), bin(int(point.y), y0, height)
		result.Grid[y][x]++
	}
	return result
}

func bin(value, origin, span int) int {
	return min(gridSize-1, int(float64(value-origin)/float64(span)*gridSize))
}

type ignoredJSON struct{}

func (*ignoredJSON) UnmarshalJSON([]byte) error { return nil }

func openObject(decoder *json.Decoder) (bool, error) {
	token, err := decoder.Token()
	if err != nil || token == nil {
		return false, err
	}
	if token != json.Delim('{') {
		return false, errors.New("expected a position object")
	}
	return true, nil
}

func readRounds(decoder *json.Decoder, filter selection) (*heatmap, error) {
	opened, err := openObject(decoder)
	if !opened || err != nil {
		return nil, err
	}
	var a accumulation
	seen := make(map[string]struct{})
	for decoder.More() {
		key, err := decoder.Token()
		if err != nil {
			return nil, err
		}
		number := key.(string)
		if _, exists := seen[number]; exists {
			return nil, errors.New("duplicate position round")
		}
		seen[number] = struct{}{}
		var data round
		// Buffer one round instead of the full JSON document. Keep only selected
		// live coordinates across rounds, since grid bins need the global bounds.
		if err := decoder.Decode(&data); err != nil {
			return nil, err
		}
		a.addRound(data, number, filter)
	}
	if _, err := decoder.Token(); err != nil {
		return nil, err
	}
	return a.heatmap(), nil
}

func readPositions(decoder *json.Decoder, filter selection) (*heatmap, error) {
	opened, err := openObject(decoder)
	if !opened || err != nil {
		return nil, err
	}
	var result *heatmap
	seen := false
	for decoder.More() {
		key, err := decoder.Token()
		if err != nil {
			return nil, err
		}
		if key == "rounds" {
			if seen {
				return nil, errors.New("duplicate rounds object")
			}
			seen = true
			result, err = readRounds(decoder, filter)
		} else {
			err = decoder.Decode(new(ignoredJSON))
		}
		if err != nil {
			return nil, err
		}
	}
	_, err = decoder.Token()
	return result, err
}

func run(src io.Reader, dst io.Writer) error {
	limited := &io.LimitedReader{R: src, N: maxInput + 1}
	reader := bufio.NewReader(limited)
	line, err := reader.ReadSlice('\n')
	if err != nil {
		return err
	}
	var filter selection
	if err := json.Unmarshal(line, &filter); err != nil {
		return err
	}
	decoder := json.NewDecoder(reader)
	result, err := readPositions(decoder, filter)
	if err != nil {
		return err
	}
	if err := decoder.Decode(new(ignoredJSON)); err != io.EOF || limited.N == 0 {
		return errors.New("unexpected input after positions or input too large")
	}
	return json.NewEncoder(dst).Encode(result)
}

func main() {
	if err := run(os.Stdin, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, "could not compute heatmap")
		os.Exit(1)
	}
}
