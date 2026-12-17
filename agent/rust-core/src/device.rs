//! Bounded HTTPS client for DemoLens device authorization.
use std::fmt;
use std::io::Read;
use std::thread;
use std::time::{Duration, Instant};

use anyhow::{Result, bail, ensure};
use reqwest::blocking::{Client as HttpClient, RequestBuilder, Response};
use reqwest::{Method, StatusCode, header, redirect, retry};
use serde::{Deserialize, de::DeserializeOwned};
use serde_json::json;
use url::Url;

use demolens_core::queue::Summary;

const MAX_RESPONSE: u64 = 16 * 1024;
const REQUEST_TIMEOUT: Duration = Duration::from_secs(12);
const MAX_CODE_AGE: u64 = 600;
const DEFAULT_POLL: u64 = 5;

pub struct Client {
    http: HttpClient,
    origin: String,
    request_timeout: Duration,
}

#[derive(Deserialize)]
pub struct Tokens {
    pub access_token: String,
    pub refresh_token: String,
    pub expires_in: u64,
}

#[derive(Deserialize)]
pub struct Identity {
    pub device_id: u64,
    pub account_id: u64,
    pub username: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Failure {
    Unauthorized,
    InvalidGrant,
    RefreshUncertain,
    Expired,
    Denied,
    Protocol,
    Timeout,
    Network,
}

impl fmt::Display for Failure {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            Self::Unauthorized => "Device authorization is no longer valid",
            Self::InvalidGrant => "The server rejected the device refresh token",
            Self::RefreshUncertain => "The server may have rotated the device credentials",
            Self::Expired => "The authorization code expired",
            Self::Denied => "Device authorization was denied",
            Self::Protocol => "Unexpected device authorization response",
            Self::Timeout => "The device authorization request timed out",
            Self::Network => "The device authorization request failed",
        })
    }
}

impl std::error::Error for Failure {}

#[derive(Deserialize)]
struct Code {
    device_code: String,
    user_code: String,
    verification_uri: String,
    expires_in: u64,
    interval: Option<u64>,
}

#[derive(Deserialize)]
struct TokenResponse {
    #[serde(flatten)]
    tokens: Tokens,
    token_type: String,
    device_id: Option<u64>,
}

#[derive(Deserialize)]
struct ErrorResponse {
    error: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SummaryReceipt {
    id: u64,
}

enum Poll {
    Pending,
    SlowDown,
    Granted(u64, Tokens),
}

impl Client {
    pub fn new(origin: &str) -> Result<Self> {
        let origin = parse_origin(origin)?;
        let http = HttpClient::builder()
            .https_only(true)
            .no_proxy()
            .redirect(redirect::Policy::none())
            .retry(retry::never())
            .timeout(REQUEST_TIMEOUT)
            .connect_timeout(Duration::from_secs(5))
            .build()
            .map_err(|_| Failure::Network)?;
        Ok(Self {
            http,
            origin,
            request_timeout: REQUEST_TIMEOUT,
        })
    }

    pub fn origin(&self) -> &str {
        &self.origin
    }

    pub fn link(&self, show: impl FnOnce(&str, &str)) -> Result<(u64, Tokens)> {
        let start = Instant::now();
        let response = send(self.request(Method::POST, "code").json(&json!({
            "name": "DemoLens Desktop",
            "os": std::env::consts::OS,
            "version": env!("CARGO_PKG_VERSION"),
        })))?;
        require_status(response.status(), StatusCode::OK)?;
        let code: Code = decode(response)?;
        let uri = validate_code(&code)?;
        let expires = start + Duration::from_secs(code.expires_in);
        ensure!(Instant::now() < expires, Failure::Expired);
        show(uri.as_str(), &code.user_code);

        let mut interval = Duration::from_secs(code.interval.unwrap_or(DEFAULT_POLL));
        loop {
            let remaining = expires.saturating_duration_since(Instant::now());
            thread::sleep(interval.min(remaining));
            let remaining = expires.saturating_duration_since(Instant::now());
            ensure!(!remaining.is_zero(), Failure::Expired);
            let response = send(
                self.request(Method::POST, "token")
                    .timeout(remaining.min(self.request_timeout))
                    .json(&json!({ "device_code": code.device_code })),
            );
            match response {
                Ok(response) => match classify_poll(response) {
                    Ok(Poll::Pending) => {}
                    Ok(Poll::SlowDown) => interval += Duration::from_secs(5),
                    Ok(Poll::Granted(id, tokens)) => return Ok((id, tokens)),
                    Err(Failure::Timeout) => interval *= 2,
                    Err(err) => return Err(err.into()),
                },
                Err(Failure::Timeout) => interval *= 2,
                Err(err) => return Err(err.into()),
            }
        }
    }

    pub fn refresh(&self, refresh: &str) -> Result<Tokens> {
        ensure!(valid_secret(refresh), Failure::Protocol);
        // A response can be lost after the server rotates the token. Never
        // retry automatically, including when a response cannot be decoded.
        let response = send(
            self.request(Method::POST, "refresh")
                .json(&json!({ "refresh_token": refresh })),
        )
        .map_err(|_| Failure::RefreshUncertain)?;
        match response.status() {
            StatusCode::OK => decode(response)
                .and_then(validate_tokens)
                .map(|(_, tokens)| tokens)
                .map_err(|_| Failure::RefreshUncertain.into()),
            StatusCode::BAD_REQUEST
                if decode::<ErrorResponse>(response).is_ok_and(|r| r.error == "invalid_grant") =>
            {
                bail!(Failure::InvalidGrant)
            }
            _ => bail!(Failure::RefreshUncertain),
        }
    }

    pub fn identify(&self, access: &str) -> Result<Identity> {
        let response = send(
            self.request(Method::GET, "self")
                .header(header::AUTHORIZATION, authorization(access)?),
        )?;
        require_status(response.status(), StatusCode::OK)?;
        let id: Identity = decode(response)?;
        ensure!(
            id.device_id > 0
                && id.account_id > 0
                && !id.username.is_empty()
                && id.username.len() <= 600
                && !id.username.chars().any(char::is_control),
            Failure::Protocol
        );
        Ok(id)
    }

    pub fn unlink(&self, access: &str) -> Result<()> {
        let response = send(
            self.request(Method::DELETE, "self")
                .header(header::AUTHORIZATION, authorization(access)?),
        )?;
        Ok(require_status(response.status(), StatusCode::NO_CONTENT)?)
    }

    pub fn sync_one(&self, access: &str, summary: &Summary) -> Result<u64> {
        summary.validate()?;
        let response = send(
            self.request(Method::POST, "summaries")
                .header(header::AUTHORIZATION, authorization(access)?)
                .json(&json!({
                    "schema_version": summary.schema_version,
                    "sha256": summary.sha256,
                    "file_size": summary.file_size,
                    "parser_version": summary.parser_version,
                    "rounds": summary.rounds,
                    "highlights": summary.highlights,
                })),
        )?;
        if response.status() != StatusCode::CREATED {
            require_status(response.status(), StatusCode::OK)?;
        }
        let receipt: SummaryReceipt = decode(response)?;
        ensure!(
            receipt.id > 0 && receipt.id <= i64::MAX as u64,
            Failure::Protocol
        );
        Ok(receipt.id)
    }

    fn request(&self, method: Method, name: &str) -> RequestBuilder {
        // The request-level timeout caps the entire transfer. The blocking
        // client-level timeout alone can restart for each body read.
        self.http
            .request(method, self.endpoint(name))
            .timeout(self.request_timeout)
    }

    fn endpoint(&self, name: &str) -> String {
        format!("{}/api/v1/auth/device/{name}", self.origin)
    }
}

fn authorization(access: &str) -> Result<header::HeaderValue> {
    ensure!(valid_secret(access), Failure::Protocol);
    let mut value = header::HeaderValue::from_str(&format!("Device {access}"))
        .map_err(|_| Failure::Protocol)?;
    value.set_sensitive(true);
    Ok(value)
}

fn parse_origin(value: &str) -> Result<String> {
    let uri = https_url(value)?;
    // Inspect the raw path as URL parsing can normalize dot segments away.
    let authority_path = &value["https://".len()..];
    ensure!(
        uri.query().is_none()
            && uri.fragment().is_none()
            && authority_path
                .split_once('/')
                .is_none_or(|(_, path)| path.is_empty()),
        Failure::Protocol
    );
    Ok(uri.origin().ascii_serialization())
}

fn https_url(value: &str) -> Result<Url> {
    ensure!(
        value.starts_with("https://")
            && value.len() <= 2048
            && !value.contains('\\')
            && !value.chars().any(|c| c.is_control() || c.is_whitespace()),
        Failure::Protocol
    );
    let url = Url::parse(value).map_err(|_| Failure::Protocol)?;
    let authority = value["https://".len()..].split(['/', '?', '#']).next();
    ensure!(
        authority.is_some_and(|authority| !authority.is_empty() && !authority.contains('@'))
            && url.host().is_some()
            && url.username().is_empty()
            && url.password().is_none(),
        Failure::Protocol
    );
    Ok(url)
}

fn valid_secret(value: &str) -> bool {
    (16..=256).contains(&value.len())
        && value
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
}

fn validate_code(code: &Code) -> Result<Url> {
    let valid_user_code = code.user_code.split_once('-').is_some_and(|(left, right)| {
        [left, right].iter().all(|part| {
            part.len() == 4
                && part
                    .bytes()
                    .all(|b| b.is_ascii_uppercase() || b.is_ascii_digit())
        })
    });
    ensure!(
        valid_user_code
            && valid_secret(&code.device_code)
            && (1..=MAX_CODE_AGE).contains(&code.expires_in)
            && (1..=MAX_CODE_AGE).contains(&code.interval.unwrap_or(DEFAULT_POLL)),
        Failure::Protocol
    );
    https_url(&code.verification_uri)
}

fn validate_tokens(response: TokenResponse) -> Result<(Option<u64>, Tokens), Failure> {
    let tokens = response.tokens;
    if response.token_type != "Device"
        || !valid_secret(&tokens.access_token)
        || !valid_secret(&tokens.refresh_token)
        || !(1..=3600).contains(&tokens.expires_in)
    {
        return Err(Failure::Protocol);
    }
    Ok((response.device_id, tokens))
}

fn classify_poll(response: Response) -> Result<Poll, Failure> {
    match response.status() {
        StatusCode::OK => {
            let (id, tokens) = validate_tokens(decode(response)?)?;
            Ok(Poll::Granted(
                id.filter(|id| *id > 0).ok_or(Failure::Protocol)?,
                tokens,
            ))
        }
        StatusCode::BAD_REQUEST => match decode::<ErrorResponse>(response)?.error.as_str() {
            "authorization_pending" => Ok(Poll::Pending),
            "slow_down" => Ok(Poll::SlowDown),
            "expired_token" => Err(Failure::Expired),
            "access_denied" => Err(Failure::Denied),
            _ => Err(Failure::Protocol),
        },
        _ => Err(Failure::Protocol),
    }
}

fn require_status(actual: StatusCode, expected: StatusCode) -> Result<(), Failure> {
    match actual {
        status if status == expected => Ok(()),
        StatusCode::UNAUTHORIZED => Err(Failure::Unauthorized),
        _ => Err(Failure::Protocol),
    }
}

fn send(request: RequestBuilder) -> Result<Response, Failure> {
    request.send().map_err(|error| {
        if error.is_timeout() {
            Failure::Timeout
        } else {
            Failure::Network
        }
    })
}

fn decode<T: DeserializeOwned>(response: Response) -> Result<T, Failure> {
    if response
        .content_length()
        .is_some_and(|length| length > MAX_RESPONSE)
    {
        return Err(Failure::Protocol);
    }
    let mut bytes = Vec::new();
    response
        .take(MAX_RESPONSE + 1)
        .read_to_end(&mut bytes)
        .map_err(|error| {
            if error.kind() == std::io::ErrorKind::TimedOut
                || error
                    .get_ref()
                    .and_then(|source| source.downcast_ref::<reqwest::Error>())
                    .is_some_and(reqwest::Error::is_timeout)
            {
                Failure::Timeout
            } else {
                Failure::Network
            }
        })?;
    if bytes.len() as u64 > MAX_RESPONSE {
        return Err(Failure::Protocol);
    }
    serde_json::from_slice(&bytes).map_err(|_| Failure::Protocol)
}

#[cfg(test)]
mod tests;
