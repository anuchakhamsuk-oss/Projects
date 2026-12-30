use std::{
    io::{Read, Write},
    net::{Ipv4Addr, SocketAddr, TcpStream},
    time::Duration,
};

pub const PORT: u16 = 8765;

/// True only when the process on the port identifies itself as Revenue OS.
pub fn is_healthy() -> bool {
    fetch_health().is_some_and(|response| is_revenue_os(&response))
}

fn fetch_health() -> Option<String> {
    let timeout = Duration::from_secs(2);
    let addr = SocketAddr::from((Ipv4Addr::LOCALHOST, PORT));
    let mut stream = TcpStream::connect_timeout(&addr, timeout).ok()?;
    stream.set_read_timeout(Some(timeout)).ok()?;
    stream.set_write_timeout(Some(timeout)).ok()?;
    // HTTP/1.0 rules out a chunked body, so reading to the end of the stream is enough.
    write!(
        stream,
        "GET /api/health HTTP/1.0\r\nHost: 127.0.0.1:{PORT}\r\nAccept: application/json\r\n\r\n"
    )
    .ok()?;
    let mut response = String::new();
    stream.take(64 * 1024).read_to_string(&mut response).ok()?;
    Some(response)
}

fn is_revenue_os(response: &str) -> bool {
    let Some((head, body)) = response.split_once("\r\n\r\n") else {
        return false;
    };
    let ok_status = head.starts_with("HTTP/1.") && head.split(' ').nth(1) == Some("200");
    ok_status
        && serde_json::from_str::<serde_json::Value>(body)
            .is_ok_and(|v| v["app"] == "revenue-os" && v["ok"] == true)
}

/// Runs the task that install.ps1 registered. Fire and forget: the health poll decides the outcome.
#[cfg(windows)]
pub fn request_start() {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let root = std::env::var("SystemRoot").unwrap_or_else(|_| r"C:\Windows".into());
    let _ = std::process::Command::new(format!(r"{root}\System32\schtasks.exe"))
        .args(["/run", "/tn", "RevenueOS Backend"])
        .creation_flags(CREATE_NO_WINDOW)
        .spawn();
}

#[cfg(not(windows))]
pub fn request_start() {}

#[cfg(test)]
mod tests {
    use super::is_revenue_os;

    #[test]
    fn accepts_only_a_healthy_revenue_os() {
        let ok = "HTTP/1.1 200 OK\r\ncontent-type: application/json\r\n\r\n";
        assert!(is_revenue_os(&format!(
            "{ok}{{\"app\":\"revenue-os\",\"ok\":true,\"version\":\"0.1.0\"}}"
        )));
        assert!(!is_revenue_os(&format!(
            "{ok}{{\"app\":\"revenue-os\",\"ok\":false}}"
        )));
        assert!(!is_revenue_os(&format!(
            "{ok}{{\"app\":\"other\",\"ok\":true}}"
        )));
        assert!(!is_revenue_os(&format!("{ok}<html></html>")));
        assert!(!is_revenue_os(
            "HTTP/1.1 503 Service Unavailable\r\n\r\n{\"app\":\"revenue-os\",\"ok\":true}"
        ));
        assert!(!is_revenue_os(""));
    }
}
