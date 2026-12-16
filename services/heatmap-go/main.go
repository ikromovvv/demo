// Compute one heatmap from a selection line followed by stored position JSON.
package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
)

const gridSize = 48
const maxInput = 16 << 20

type selection struct {
	SteamID string              `json:"steamid"`
	Side    string              `json:"side"`
	Teams   map[string][]string `json:"teams"`
}

type positions struct {
	Rounds map[string]round `json:"rounds"`
}

type round struct {
	Players map[string][]*[5]int `json:"p"`
}

type heatmap struct {
	Grid    [gridSize][gridSize]int `json:"grid"`
	Bounds  [4]int                  `json:"bounds"`
	Samples int                     `json:"samples"`
}

func build(data positions, filter selection) (*heatmap, error) {
	result := new(heatmap)
	seen := false
	for _, round := range data.Rounds {
		for _, track := range round.Players {
			for _, point := range track {
				if point == nil {
					continue
				}
				x, y := point[0], point[1]
				// Restrict coordinates so differences and bin counts fit the Go integer type.
				const limit = 1 << 29
				if x < -limit || x > limit || y < -limit || y > limit {
					return nil, errors.New("position coordinate out of range")
				}
				if !seen {
					result.Bounds = [4]int{x, y, x, y}
					seen = true
				}
				b := &result.Bounds
				b[0], b[1] = min(b[0], x), min(b[1], y)
				b[2], b[3] = max(b[2], x), max(b[3], y)
			}
		}
	}
	if !seen {
		return nil, nil
	}

	x0, y0, x1, y1 := result.Bounds[0], result.Bounds[1], result.Bounds[2], result.Bounds[3]
	width, height := max(x1-x0, 1), max(y1-y0, 1)
	for n, round := range data.Rounds {
		terrorists, exists := filter.Teams[n]
		if !exists {
			continue
		}
		for player, track := range round.Players {
			if filter.SteamID != "" && player != filter.SteamID {
				continue
			}
			side := "CT"
			for _, member := range terrorists {
				if member == player {
					side = "T"
					break
				}
			}
			if filter.Side != "all" && side != filter.Side {
				continue
			}
			for _, point := range track {
				if point == nil || point[3] <= 0 {
					continue
				}
				x := bin(point[0], x0, width)
				y := bin(point[1], y0, height)
				result.Grid[y][x]++
				result.Samples++
			}
		}
	}
	return result, nil
}

func bin(value, origin, span int) int {
	return min(gridSize-1, int(float64(value-origin)/float64(span)*gridSize))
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
	var data positions
	decoder := json.NewDecoder(reader)
	if err := decoder.Decode(&data); err != nil {
		return err
	}
	if err := decoder.Decode(new(any)); err != io.EOF || limited.N == 0 {
		return errors.New("unexpected input after positions or input too large")
	}
	result, err := build(data, filter)
	if err != nil {
		return err
	}
	return json.NewEncoder(dst).Encode(result)
}

func main() {
	if err := run(os.Stdin, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, "could not compute heatmap")
		os.Exit(1)
	}
}
