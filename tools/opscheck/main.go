// Command opscheck exercises the local API without exposing tokens or following redirects.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"math"
	"net/http"
	"os"
	"slices"
	"sort"
	"strconv"
	"strings"
	"time"
)

const (
	operator            = "demolens_render_operator_last_seen_seconds"
	queue               = "demolens_render_queue_oldest_seconds"
	stuck               = "demolens_render_stuck_jobs"
	parseRecoveryDue    = "demolens_parse_recovery_due"
	parseSampleInterval = 16 * time.Second
)

type client struct {
	host string
	http *http.Client
}

func local(port int) client {
	return client{fmt.Sprintf("http://127.0.0.1:%d/api/v1/", port), &http.Client{
		Transport: &http.Transport{MaxConnsPerHost: 8, MaxIdleConnsPerHost: 8},
		Timeout:   5 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}}
}

func (c client) get(ctx context.Context, route, token string) ([]byte, error) {
	req, err := http.NewRequestWithContext(ctx, "GET", c.host+route, nil)
	if err != nil {
		return nil, errors.New("invalid request")
	}
	if token != "" {
		req.Header.Set("Authorization", "Bearer "+token)
	}
	resp, err := c.http.Do(req)
	if err != nil {
		return nil, errors.New("API unavailable")
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return nil, fmt.Errorf("%s HTTP %d", route, resp.StatusCode)
	}
	b, err := io.ReadAll(io.LimitReader(resp.Body, 65537))
	if err != nil || len(b) > 65536 {
		return nil, errors.New("invalid response size")
	}
	return b, nil
}

func gauges(b []byte, names ...string) (map[string]float64, error) {
	values := map[string]float64{}
	for _, line := range strings.Split(string(b), "\n") {
		f := strings.Fields(line)
		if len(f) == 0 || !slices.Contains(names, f[0]) {
			continue
		}
		if len(f) != 2 {
			return nil, errors.New("malformed gauge")
		}
		v, err := strconv.ParseFloat(f[1], 64)
		_, exists := values[f[0]]
		if err != nil || exists || math.IsNaN(v) || math.IsInf(v, 0) || (v < 0 && !(f[0] == operator && v == -1)) {
			return nil, errors.New("invalid gauge")
		}
		values[f[0]] = v
	}
	return values, nil
}

func alerts(b []byte, maxAge, maxQueue float64) ([]string, error) {
	values, err := gauges(b, operator, queue, stuck)
	if err != nil {
		return nil, err
	}
	if len(values) != 3 {
		return nil, errors.New("missing render gauge")
	}
	out := []string{}
	if values[stuck] > 0 {
		out = append(out, "render_jobs_stuck")
	}
	if values[queue] > maxQueue {
		out = append(out, "render_queue_delayed")
	}
	if values[operator] < 0 {
		out = append(out, "operator_unobserved")
	} else if values[operator] > maxAge {
		out = append(out, "operator_offline")
	}
	return out, nil
}

func checkAlertOptions(token string, maxAge, maxQueue time.Duration, maxDue int) error {
	if token == "" {
		return errors.New("set METRICS_TOKEN")
	}
	if maxDue >= 0 && maxAge == 0 && maxQueue == 0 {
		return nil
	}
	if maxAge <= 0 || maxQueue <= 0 {
		return errors.New("set both -max-operator-age and -max-queue-age, or use -max-parse-recovery-due alone")
	}
	return nil
}

func (c client) checkAlertSamples(ctx context.Context, token string, first []byte, maxAge, maxQueue time.Duration, maxDue int, interval time.Duration) error {
	sample := first
	var issues []string
	finish := func(err error) error {
		if len(issues) == 0 {
			return err
		}
		alert := errors.New(strings.Join(issues, ","))
		if err == nil {
			return alert
		}
		return errors.Join(alert, err)
	}
	// Three consecutive samples span two intervals and outlast a normal 30s recovery tick.
	for i := 0; ; i++ {
		if err := ctx.Err(); err != nil {
			return finish(err)
		}
		if maxAge > 0 {
			renderIssues, err := alerts(sample, maxAge.Seconds(), maxQueue.Seconds())
			if err != nil {
				return finish(err)
			}
			for _, issue := range renderIssues {
				if !slices.Contains(issues, issue) {
					issues = append(issues, issue)
				}
			}
		}
		if maxDue < 0 {
			return finish(nil)
		}
		values, err := gauges(sample, parseRecoveryDue)
		if err != nil {
			return finish(fmt.Errorf("parser recovery: %w", err))
		}
		due, found := values[parseRecoveryDue]
		if !found {
			return finish(errors.New("missing parser recovery gauge"))
		}
		if due != math.Trunc(due) {
			return finish(errors.New("invalid parser recovery count"))
		}
		if due <= float64(maxDue) {
			return finish(nil)
		}
		if i == 2 {
			issues = append(issues, "parse_recovery_backlog")
			return finish(nil)
		}
		timer := time.NewTimer(interval)
		select {
		case <-ctx.Done():
			timer.Stop()
			return finish(ctx.Err())
		case <-timer.C:
		}
		sample, err = c.get(ctx, "metrics", token)
		if err != nil {
			return finish(err)
		}
	}
}

type result struct {
	Requests, Workers, Failures int
	P50ms, P95ms, P99ms         *float64
	ElapsedSeconds              float64
}

func (c client) load(ctx context.Context, n, workers int) result {
	start := time.Now()
	samples := make(chan time.Duration, n)
	for i := 0; i < workers; i++ {
		go func(offset int) {
			for j := offset; j < n; j += workers {
				t := time.Now()
				body, err := c.get(ctx, "ready", "")
				var r struct{ Status string }
				if err != nil || json.Unmarshal(body, &r) != nil || r.Status != "ok" {
					samples <- -1
				} else {
					samples <- time.Since(t)
				}
			}
		}(i)
	}
	times := make([]float64, 0, n)
	for i := 0; i < n; i++ {
		if d := <-samples; d >= 0 {
			times = append(times, float64(d)/1e6)
		}
	}
	elapsed := time.Since(start).Seconds()
	sort.Float64s(times)
	pct := func(p int) *float64 {
		if len(times) == 0 {
			return nil
		}
		return &times[(len(times)*p-1)/100]
	}
	return result{n, workers, n - len(times), pct(50), pct(95), pct(99), elapsed}
}

func run() error {
	port := flag.Int("port", 8000, "loopback API port")
	n := flag.Int("requests", 0, "readiness requests, 1..1000 for load mode, 0 for alert check")
	w := flag.Int("workers", 2, "concurrent requests (1..8)")
	age := flag.Duration("max-operator-age", 0, "allowed operator silence, measured in staging")
	delay := flag.Duration("max-queue-age", 0, "allowed queue age, measured in staging")
	parseDue := flag.Int("max-parse-recovery-due", -1, "allowed parser jobs due for recovery (-1 disables)")
	flag.Parse()
	if *port < 1 || *port > 65535 || *w < 1 || *w > 8 || *n < 0 || *n > 1000 {
		return errors.New("invalid port or load limits")
	}
	if *parseDue < -1 || (*parseDue >= 0 && *n > 0) {
		return errors.New("invalid -max-parse-recovery-due for this mode")
	}
	c := local(*port)
	ctx, cancel := context.WithTimeout(context.Background(), time.Minute)
	defer cancel()
	if *n > 0 {
		r := c.load(ctx, *n, *w)
		if err := json.NewEncoder(os.Stdout).Encode(r); err != nil {
			return err
		}
		if r.Failures > 0 {
			return errors.New("readiness failures")
		}
		return nil
	}
	token := os.Getenv("METRICS_TOKEN")
	if err := checkAlertOptions(token, *age, *delay, *parseDue); err != nil {
		return err
	}
	b, err := c.get(ctx, "metrics", token)
	if err != nil {
		return err
	}
	if err := c.checkAlertSamples(ctx, token, b, *age, *delay, *parseDue, parseSampleInterval); err != nil {
		return err
	}
	switch {
	case *parseDue < 0:
		fmt.Println("render checks passed")
	case *age == 0:
		fmt.Println("parser recovery checks passed")
	default:
		fmt.Println("render and parser recovery checks passed")
	}
	return nil
}
func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
