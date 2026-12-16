package main

import (
	"bytes"
	"encoding/json"
	"strings"
	"testing"
)

func TestPlottedCountsAndBounds(t *testing.T) {
	input := `{"steamid":"","side":"CT","teams":{"1":["t"],"2":["ct"]}}
{"rounds":{"1":{"p":{"t":[[0,0,0,100]],"ct":[[10,10,0,50,20],null]}},"2":{"p":{"t":[[0,0,0,100]],"ct":[[0,0,0,100],[20,20,0,0]]}},"3":{"p":{"t":[[-20,-20,0,100]]}}}}`
	var output bytes.Buffer
	if err := run(strings.NewReader(input), &output); err != nil {
		t.Fatal(err)
	}
	var result heatmap
	if err := json.Unmarshal(output.Bytes(), &result); err != nil {
		t.Fatal(err)
	}
	if result.Bounds != [4]int{-20, -20, 20, 20} || result.Samples != 2 || result.Grid[36][36] != 1 || result.Grid[24][24] != 1 {
		t.Fatalf("unexpected heatmap: bounds=%v samples=%d", result.Bounds, result.Samples)
	}
}

func TestMissingPointsAndTrailingData(t *testing.T) {
	valid := "{\"side\":\"all\"}\n" + `{"rounds":{"1":{"p":{"a":[null]}}}}`
	var output bytes.Buffer
	if err := run(strings.NewReader(valid), &output); err != nil || output.String() != "null\n" {
		t.Fatalf("unexpected output for empty positions: %s %v", output.String(), err)
	}
	for _, invalid := range []string{valid + "{}", valid + strings.Repeat(" ", maxInput)} {
		if err := run(strings.NewReader(invalid), &output); err == nil {
			t.Fatal("invalid input was accepted")
		}
	}
}
