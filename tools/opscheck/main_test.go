package main

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestRenderConditions(t *testing.T) {
	for _, tc := range []struct{ a, q, s, want string }{
		{"60", "30", "0", ""}, {"61", "30", "0", "operator_offline"}, {"-1", "31", "2", "render_jobs_stuck,render_queue_delayed,operator_unobserved"},
	} {
		b := fmt.Sprintf("# HELP example\n%s %s\n%s %s\n%s %s\n", operator, tc.a, queue, tc.q, stuck, tc.s)
		got, err := alerts([]byte(b), 60, 30)
		if err != nil || strings.Join(got, ",") != tc.want {
			t.Fatal(got, err)
		}
	}
	for _, bad := range []string{"", operator + " NaN", operator + " -2", operator + " 1\n" + operator + " 2"} {
		if _, err := alerts([]byte(queue+" 0\n"+stuck+" 0\n"+bad), 60, 30); err == nil {
			t.Fatal(bad)
		}
	}
}

func TestParseRecoveryBacklog(t *testing.T) {
	if 2*parseSampleInterval <= 30*time.Second {
		t.Fatal("confirmation must outlast a recovery tick")
	}
	for _, tc := range []struct {
		name, first string
		followups   []string
		want        string
	}{
		{"at limit", "2", nil, ""},
		{"recovers after one high sample", "3", []string{"2"}, ""},
		{"recovers after two high samples", "4", []string{"3", "0"}, ""},
		{"persistent", "3", []string{"4", "3"}, "parse_recovery_backlog"},
		{"missing on repeat", "3", []string{""}, "missing parser recovery gauge"},
		{"failed repeat", "3", []string{"HTTP error"}, "metrics HTTP 503"},
		{"malformed repeat", "3", []string{"three"}, "parser recovery: invalid gauge"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var requests atomic.Int32
			s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.URL.Path != "/metrics" || r.Header.Get("Authorization") != "Bearer test" {
					t.Error("expected protected metrics request")
				}
				index := int(requests.Add(1)) - 1
				if index >= len(tc.followups) || tc.followups[index] == "HTTP error" {
					w.WriteHeader(http.StatusServiceUnavailable)
					return
				}
				if tc.followups[index] != "" {
					fmt.Fprintf(w, "%s %s\n", parseRecoveryDue, tc.followups[index])
				}
			}))
			defer s.Close()
			c := local(1)
			c.host = s.URL + "/"
			err := c.checkAlertSamples(context.Background(), "test", []byte(parseRecoveryDue+" "+tc.first), 0, 0, 2, time.Millisecond)
			var got string
			if err != nil {
				got = err.Error()
			}
			if got != tc.want || int(requests.Load()) != len(tc.followups) {
				t.Fatalf("error %q, HTTP requests %d; want %q and %d", got, requests.Load(), tc.want, len(tc.followups))
			}
		})
	}
}

func TestParseRecoveryInvalidGauges(t *testing.T) {
	for _, data := range []string{
		"", parseRecoveryDue, parseRecoveryDue + " 1 0", parseRecoveryDue + " -1",
		parseRecoveryDue + " NaN", parseRecoveryDue + " +Inf", parseRecoveryDue + " 1.5",
		parseRecoveryDue + " 1\n" + parseRecoveryDue + " 2",
	} {
		if err := (client{}).checkAlertSamples(context.Background(), "test", []byte(data), 0, 0, 0, time.Hour); err == nil {
			t.Fatalf("accepted %q", data)
		}
	}
}

func TestParseRecoveryCancellation(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Millisecond)
	defer cancel()
	err := (client{}).checkAlertSamples(ctx, "test", []byte(parseRecoveryDue+" 3"), 0, 0, 2, time.Hour)
	if !errors.Is(err, context.DeadlineExceeded) {
		t.Fatal(err)
	}
}

func TestAlertOptions(t *testing.T) {
	for _, tc := range []struct {
		age, queue time.Duration
		maxDue     int
		valid      bool
	}{
		{time.Minute, time.Minute, -1, true},
		{time.Minute, time.Minute, 0, true},
		{0, 0, 0, true},
		{0, 0, -1, false},
		{time.Minute, 0, 1, false},
		{0, time.Minute, 1, false},
		{-time.Minute, -time.Minute, 1, false},
	} {
		if err := checkAlertOptions("test", tc.age, tc.queue, tc.maxDue); (err == nil) != tc.valid {
			t.Fatalf("unexpected validation for %+v: %v", tc, err)
		}
	}
}

func TestCombinedAlertSamples(t *testing.T) {
	sample := func(age, stuckCount, parseCount int) string {
		return fmt.Sprintf("%s %d\n%s 0\n%s %d\n%s %d\n", operator, age, queue, stuck, stuckCount, parseRecoveryDue, parseCount)
	}
	for _, tc := range []struct {
		name, first, repeat, want string
		requests                  int
	}{
		{"both queues alert", sample(0, 1, 3), sample(0, 1, 3), "render_jobs_stuck,parse_recovery_backlog", 2},
		{"render alerts later during parser recovery", sample(0, 0, 3), sample(61, 0, 0), "operator_offline", 1},
		{"first render alert survives a healthy repeat", sample(0, 1, 3), sample(0, 0, 0), "render_jobs_stuck", 1},
		{"render-only compatible with old server", fmt.Sprintf("%s 0\n%s 0\n%s 0\n", operator, queue, stuck), "", "", 0},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var requests atomic.Int32
			s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				requests.Add(1)
				fmt.Fprint(w, tc.repeat)
			}))
			defer s.Close()
			c := local(1)
			c.host = s.URL + "/"
			limit := 2
			if tc.repeat == "" {
				limit = -1
			}
			err := c.checkAlertSamples(context.Background(), "test", []byte(tc.first), time.Minute, time.Minute, limit, time.Millisecond)
			var got string
			if err != nil {
				got = err.Error()
			}
			if got != tc.want || int(requests.Load()) != tc.requests {
				t.Fatalf("error %q, HTTP requests %d; want %q and %d", got, requests.Load(), tc.want, tc.requests)
			}
		})
	}
}

func TestLoadAndRedirect(t *testing.T) {
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/ready":
			if r.Header.Get("Authorization") != "" {
				t.Error("credential leak")
			}
			fmt.Fprint(w, `{"status":"ok"}`)
		case "/metrics":
			if r.Header.Get("Authorization") != "Bearer test" {
				t.Error("missing auth")
			}
			http.Redirect(w, r, "/ready", 302)
		default:
			fmt.Fprint(w, "bad data")
		}
	}))
	defer s.Close()
	c := local(1)
	c.host = s.URL + "/"
	ctx := context.Background()
	if _, err := c.get(ctx, "metrics", "test"); err == nil {
		t.Fatal("followed redirect")
	}
	r := c.load(ctx, 17, 3)
	if r.Failures != 0 || *r.P50ms > *r.P95ms || *r.P95ms > *r.P99ms {
		t.Fatal(r)
	}
	c.host += "bad/"
	if bad := c.load(ctx, 5, 2); bad.Failures != 5 || bad.P50ms != nil || bad.P95ms != nil || bad.P99ms != nil {
		t.Fatal("malformed responses accepted")
	}
}
