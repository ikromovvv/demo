package main

import (
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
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
