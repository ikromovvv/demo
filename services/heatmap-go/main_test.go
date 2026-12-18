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

func TestReplayMetadataAndEmptySamplesDoNotAffectTheHeatmap(t *testing.T) {
	input := `{"side":"all", "teams":{"1":[]}}
{"economy":[{"rounds":{"1":{"p":{"a":[[-999,999,0,100]]}}}}],
 "rounds":{"1":{"t":[1,2,3,4,5],"p":{"a":[null, [], [2, 3, 0, 40], [3, 4, 0, -1, 0], [4, 5, 0, 100, 9]]}},
           "2":{"p":{"b":[[5,5,0,0]]}}},"events":{"1":[]}}`
	var output bytes.Buffer
	if err := run(strings.NewReader(input), &output); err != nil {
		t.Fatal(err)
	}
	var result heatmap
	if err := json.Unmarshal(output.Bytes(), &result); err != nil {
		t.Fatal(err)
	}
	if result.Bounds != [4]int{2, 3, 5, 5} || result.Samples != 2 || result.Grid[0][0] != 1 || result.Grid[47][32] != 1 {
		t.Fatalf("unexpected heatmap: bounds=%v samples=%d", result.Bounds, result.Samples)
	}
}

func TestMalformedPositionsFailBeforeWritingAResult(t *testing.T) {
	for _, data := range []string{
		`{"rounds":{"1":{"p":{"a":[[0,0,0]]}}}}`,
		`{"rounds":{"1":{"p":{"a":[[0,0,0,"100"]]}}}}`,
		`{"rounds":{"1":{"p":{"a":[[536870913,0,0,100]]}}}}`,
		`{"rounds":{"1":{},"1":{}}}`,
		`{"rounds":{},"rounds":{}}`,
		`{"rounds":{"1":{"p":{"a":[[0,0,0,100]]}}}`,
	} {
		var output bytes.Buffer
		if err := run(strings.NewReader("{}\n"+data), &output); err == nil || output.Len() != 0 {
			t.Errorf("invalid positions produced output: %s (%v)", data, err)
		}
	}
}
