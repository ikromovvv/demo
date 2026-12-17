use super::*;
use std::io::{BufRead, BufReader, Write};
use std::net::TcpListener;

const ACCESS: &str = "synthetic-access-token";
const REFRESH: &str = "synthetic-refresh-token";

#[test]
fn origin_accepts_only_clean_https_authority() {
    assert_eq!(
        parse_origin("https://EXAMPLE.org:443/").unwrap(),
        "https://example.org"
    );
    assert_eq!(
        parse_origin("https://[::1]:9443").unwrap(),
        "https://[::1]:9443"
    );
    for invalid in [
        "http://example.org",
        "https:///example.org",
        "https://@example.org",
        "https://example.org@other.org",
        "https://example.org/path/..",
        "https://example.org/%2e",
        "https://example.org/?",
        "https://example.org/#",
        "https://example.org\\other",
        "https://exa\tmple.org",
    ] {
        assert!(parse_origin(invalid).is_err(), "{invalid:?}");
    }
}

#[test]
fn verification_uri_is_https_and_code_must_be_display_safe() {
    let mut code = Code {
        device_code: ACCESS.to_owned(),
        user_code: "HCPD-GFJ7".into(),
        verification_uri: "https://web.example.org/settings#devices".into(),
        expires_in: 600,
        interval: None,
    };
    assert_eq!(
        validate_code(&code).unwrap().as_str(),
        code.verification_uri
    );
    for invalid in [
        "http://web.example.org/settings#devices",
        "https://web.example.org@other.org",
        "https://web.example.org/\nsettings",
    ] {
        code.verification_uri = invalid.into();
        assert!(validate_code(&code).is_err());
    }
    code.verification_uri = "https://web.example.org/settings".into();
    code.user_code = "HCPD-\x1b[0m".into();
    assert!(validate_code(&code).is_err());
    code.user_code = "HCPD-GFJ7".into();
    code.interval = Some(0);
    assert!(validate_code(&code).is_err());
    code.interval = Some(5);
    code.expires_in = 601;
    assert!(validate_code(&code).is_err());
}

#[test]
fn token_validation_and_header_redaction() {
    let ok = token_json(ACCESS, REFRESH);
    assert!(validate_tokens(serde_json::from_value(ok.clone()).unwrap()).is_ok());
    let invalid = [
        ("token_type", json!("Bearer")),
        ("access_token", json!("synthetic-\nheader-injection")),
        ("refresh_token", json!("short")),
        ("expires_in", json!(0)),
    ];
    for (key, bad) in invalid {
        let mut malformed = ok.clone();
        malformed[key] = bad;
        assert!(validate_tokens(serde_json::from_value(malformed).unwrap()).is_err());
    }
    assert!(authorization(ACCESS).unwrap().is_sensitive());
    assert!(authorization("synthetic-\nheader-injection").is_err());
}

fn token_json(access: &str, refresh: &str) -> serde_json::Value {
    json!({
        "token_type": "Device",
        "expires_in": 3600,
        "access_token": access,
        "refresh_token": refresh,
    })
}

// Loopback transport for response/status contracts. Production creates the
// HTTPS-only client and cannot be configured to use this test transport.
fn serve(
    expected: &'static str,
    headers: &str,
    body: &str,
) -> (Client, thread::JoinHandle<String>) {
    let listener = TcpListener::bind(("127.0.0.1", 0)).unwrap();
    let addr = listener.local_addr().unwrap();
    let wire = format!("{headers}\r\nConnection: close\r\n\r\n{body}");
    let server = thread::spawn(move || {
        let (mut socket, _) = listener.accept().unwrap();
        socket
            .set_read_timeout(Some(Duration::from_secs(5)))
            .unwrap();
        let mut reader = BufReader::new(&mut socket);
        let mut request = String::new();
        reader.read_line(&mut request).unwrap();
        assert!(request.starts_with(expected));
        let mut length = 0;
        loop {
            let mut line = String::new();
            reader.read_line(&mut line).unwrap();
            if line.is_empty() || line == "\r\n" {
                break;
            }
            let lower = line.to_ascii_lowercase();
            if let Some(value) = lower.strip_prefix("content-length: ") {
                length = value.trim().parse().unwrap();
            }
            request.push_str(&line);
        }
        let mut body = vec![0; length];
        reader.read_exact(&mut body).unwrap();
        request.push_str(std::str::from_utf8(&body).unwrap());
        socket.write_all(wire.as_bytes()).unwrap();
        request
    });
    let http = HttpClient::builder()
        .no_proxy()
        .redirect(redirect::Policy::none())
        .retry(retry::never())
        .timeout(Duration::from_secs(3))
        .build()
        .unwrap();
    (
        Client {
            origin: format!("http://{addr}"),
            http,
            request_timeout: Duration::from_secs(3),
        },
        server,
    )
}

#[test]
fn identify_requires_device_auth_and_rejects_redirect_or_large_body() {
    let path = "GET /api/v1/auth/device/self ";
    let (client, handle) = serve(
        path,
        "HTTP/1.1 200 OK",
        r#"{"device_id":2,"account_id":7,"username":"example-user"}"#,
    );
    let id = client.identify(ACCESS).unwrap();
    assert_eq!(
        (id.device_id, id.account_id, id.username.as_str()),
        (2, 7, "example-user")
    );
    assert!(
        handle
            .join()
            .unwrap()
            .contains(&format!("authorization: Device {ACCESS}\r\n"))
    );

    for (headers, body, error) in [
        (
            "HTTP/1.1 401 Unauthorized",
            String::new(),
            Failure::Unauthorized,
        ),
        (
            "HTTP/1.1 302 Found\r\nLocation: https://example.invalid",
            String::new(),
            Failure::Protocol,
        ),
        (
            "HTTP/1.1 200 OK",
            " ".repeat(MAX_RESPONSE as usize + 1),
            Failure::Protocol,
        ),
    ] {
        let (client, handle) = serve(path, headers, &body);
        assert_eq!(
            client.identify(ACCESS).err().unwrap().downcast_ref(),
            Some(&error)
        );
        handle.join().unwrap();
    }
}

#[test]
fn unlink_requires_204() {
    let path = "DELETE /api/v1/auth/device/self ";
    let (client, handle) = serve(path, "HTTP/1.1 204 No Content", "");
    client.unlink(ACCESS).unwrap();
    assert!(
        handle
            .join()
            .unwrap()
            .contains(&format!("authorization: Device {ACCESS}\r\n"))
    );
}

#[test]
fn refresh_reports_invalid_grant_and_never_replays_uncertain_response() {
    let path = "POST /api/v1/auth/device/refresh ";
    let (client, handle) = serve(
        path,
        "HTTP/1.1 200 OK",
        &token_json(ACCESS, REFRESH).to_string(),
    );
    assert_eq!(client.refresh(REFRESH).unwrap().refresh_token, REFRESH);
    assert!(
        handle
            .join()
            .unwrap()
            .contains(&json!({"refresh_token": REFRESH}).to_string())
    );
    for (headers, body, error) in [
        ("HTTP/1.1 200 OK", "{", Failure::RefreshUncertain),
        (
            "HTTP/1.1 500 Internal Server Error",
            "",
            Failure::RefreshUncertain,
        ),
        (
            "HTTP/1.1 400 Bad Request",
            r#"{"error":"invalid_grant"}"#,
            Failure::InvalidGrant,
        ),
    ] {
        let (client, handle) = serve(path, headers, body);
        assert_eq!(
            client.refresh(REFRESH).err().unwrap().downcast_ref(),
            Some(&error)
        );
        handle.join().unwrap();
    }
}

#[test]
fn poll_status_and_closing_errors() {
    let path = "POST /api/v1/auth/device/token ";
    for (code, kind) in [
        ("authorization_pending", Ok(Poll::Pending)),
        ("slow_down", Ok(Poll::SlowDown)),
        ("expired_token", Err(Failure::Expired)),
        ("access_denied", Err(Failure::Denied)),
        (
            "server_message_with_private_details",
            Err(Failure::Protocol),
        ),
    ] {
        let body = json!({"error": code}).to_string();
        let (client, handle) = serve(path, "HTTP/1.1 400 Bad Request", &body);
        let result = classify_poll(client.http.post(client.endpoint("token")).send().unwrap());
        assert!(match (result, kind) {
            (Ok(Poll::Pending), Ok(Poll::Pending)) | (Ok(Poll::SlowDown), Ok(Poll::SlowDown)) =>
                true,
            (Err(actual), Err(expected)) => actual == expected,
            _ => false,
        });
        handle.join().unwrap();
    }

    let mut granted = token_json(ACCESS, REFRESH);
    granted["device_id"] = json!(23);
    let (client, handle) = serve(path, "HTTP/1.1 200 OK", &granted.to_string());
    let result = classify_poll(client.http.post(client.endpoint("token")).send().unwrap());
    assert!(matches!(result, Ok(Poll::Granted(23, _))));
    handle.join().unwrap();
}

#[test]
fn request_deadline_does_not_restart_for_each_body_read() {
    let listener = TcpListener::bind(("127.0.0.1", 0)).unwrap();
    let addr = listener.local_addr().unwrap();
    let server = thread::spawn(move || {
        let (mut socket, _) = listener.accept().unwrap();
        socket
            .set_read_timeout(Some(Duration::from_secs(3)))
            .unwrap();
        let mut reader = BufReader::new(&mut socket);
        loop {
            let mut line = String::new();
            if reader.read_line(&mut line).unwrap() == 0 || line == "\r\n" {
                break;
            }
        }
        let body = br#"{"device_id":2,"account_id":7,"username":"example-user"}"#;
        write!(
            socket,
            "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
            body.len()
        )
        .unwrap();
        // No individual body read should wait for the whole request budget.
        for &byte in body {
            if socket.write_all(&[byte]).is_err() {
                break;
            }
            thread::sleep(Duration::from_millis(20));
        }
    });
    let client = Client {
        http: HttpClient::builder()
            .no_proxy()
            .timeout(Duration::from_secs(3))
            .build()
            .unwrap(),
        origin: format!("http://{addr}"),
        request_timeout: Duration::from_millis(400),
    };
    let error = client.identify(ACCESS).err().unwrap();
    assert_eq!(error.downcast_ref(), Some(&Failure::Timeout));
    server.join().unwrap();
}

fn local_summary() -> Summary {
    Summary {
        schema_version: "1".into(),
        sha256: "a".repeat(64),
        file_size: 600,
        parser_version: "0.1.1".into(),
        rounds: 16,
        highlights: 2,
    }
}

#[test]
fn sync_sends_only_confirmed_summary_fields_and_accepts_create_or_replay() {
    for status in ["200 OK", "201 Created"] {
        let (client, handle) = serve(
            "POST /api/v1/auth/device/summaries ",
            &format!("HTTP/1.1 {status}\r\nContent-Type: application/json"),
            r#"{"id":8}"#,
        );
        assert_eq!(client.sync_one(ACCESS, &local_summary()).unwrap(), 8);
        let request = handle.join().unwrap();
        let (headers, body) = request.split_at(request.find('{').unwrap());
        assert!(headers.to_ascii_lowercase().contains(&format!(
            "authorization: device {}",
            ACCESS.to_ascii_lowercase()
        )));
        assert_eq!(
            serde_json::from_str::<serde_json::Value>(body).unwrap(),
            json!({
                "schema_version": "1",
                "sha256": "a".repeat(64),
                "file_size": 600,
                "parser_version": "0.1.1",
                "rounds": 16,
                "highlights": 2,
            })
        );
    }
}

#[test]
fn sync_rejects_invalid_summary_or_receipt_and_redirect() {
    let (client, handle) = serve(
        "POST /api/v1/auth/device/summaries ",
        "HTTP/1.1 200 OK",
        r#"{"id":8}"#,
    );
    let invalid = Summary {
        parser_version: "/private/path".into(),
        ..local_summary()
    };
    assert!(client.sync_one(ACCESS, &invalid).is_err());
    assert_eq!(client.sync_one(ACCESS, &local_summary()).unwrap(), 8);
    handle.join().unwrap();

    for (headers, body) in [
        ("HTTP/1.1 200 OK", r#"{"id":0}"#),
        ("HTTP/1.1 200 OK", r#"{"id":"8"}"#),
        ("HTTP/1.1 200 OK", r#"{"id":8,"extra":1}"#),
        ("HTTP/1.1 409 Conflict", r#"{"id":8}"#),
        (
            "HTTP/1.1 307 Temporary Redirect\r\nLocation: https://example.org/",
            r#"{"id":8}"#,
        ),
    ] {
        let (client, handle) = serve("POST /api/v1/auth/device/summaries ", headers, body);
        assert!(client.sync_one(ACCESS, &local_summary()).is_err());
        handle.join().unwrap();
    }
}
