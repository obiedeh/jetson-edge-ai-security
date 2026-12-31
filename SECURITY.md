# Security Policy

## Scope

Jetson Edge Intrusion Detection is a defensive telemetry and evidence project
for Jetson-class nodes. It is not a production intrusion detection system and
makes no production deployment claim (see "Defensive Boundary" in the
[README](README.md)). Treat it as reference code: review it before running it
on a network you depend on.

Reports are welcome for problems in the code this repository ships, for
example:

- unsafe parsing of CSV, Suricata EVE JSON, PCAP or MQTT input;
- the dashboard, its API or the SQLite alert store exposing data or accepting
  input it should not;
- unsafe loading of model files or configuration;
- secrets, credentials or private identifiers committed to the repository;
- vulnerable pinned dependencies that the shipped code actually reaches.

Out of scope: detection quality of the reference models (missed or false
alerts are model limitations, not vulnerabilities; open a normal issue), and
vulnerabilities in third-party services such as AWS IoT Core or an MQTT broker
you operate yourself.

## Supported Versions

| Version | Supported |
| --- | --- |
| `main` branch | Yes |
| `v1.0.0` tag | Yes, fixes land on `main` |
| Anything older | No |

## Reporting a Vulnerability

Please report vulnerabilities privately through GitHub private vulnerability
reporting: open the repository's **Security** tab and choose
**Report a vulnerability**. Do not open a public issue, pull request or
discussion for a suspected vulnerability.

Include what you can of the following:

- the affected file, command or endpoint, and the commit or tag;
- steps or a minimal input that reproduces the problem;
- the impact you expect.

This is a single-maintainer project. Reports are acknowledged on a best-effort
basis, and a fix, when one is needed, lands on `main` with a line in
[CHANGELOG.md](CHANGELOG.md). Please allow time for a fix before any public
disclosure.
