# SpecTrail Future Execution Architecture (Option C Specification)

**Status:** Target Architectural Specification (Post-Hackathon Roadmap)  
**Date Checked:** October 2026  
**Security Classification:** Strict Container Isolation / MicroVM Worker Tier  

---

## 1. Executive Summary & Vision

In the hosted demonstration ("Option B"), SpecTrail operates in **analysis-only mode for user uploads**: natural language requirements and Python repositories are analyzed via AST extraction, lexical/structural indexing, and Nebius-powered requirement linking without executing arbitrary user code. Only the bundled, allowlisted demonstration (`examples/orders_api`) executes tests via a pristine copy through an explicitly trusted path.

**Option C** is the future architecture designed to safely execute arbitrary uploaded test suites in an isolated execution tier without risking host compromise, denial of service, network abuse, or credential theft.

---

## 2. Threat Model for Untrusted Code Execution

Executing arbitrary, untrusted Python repositories and test suites uploaded from the public internet introduces severe threat vectors:

1. **Host & Kernel Exploitation**: Kernel privilege escalation exploits (`cgroups`, `namespaces`, Linux syscall bugs) escaping traditional Docker containers.
2. **Network Abuse & Exfiltration**: Mining cryptocurrency, launching DDoS attacks, port scanning internal cloud networks (e.g., cloud metadata services like `169.254.169.254`), or exfiltrating host secrets.
3. **Denial of Service (Resource Exhaustion)**: Fork-bombs (`max pids`), infinite memory allocations (`OOM` exhaustion), disk fill attacks (generating gigabytes of temporary files), and infinite loops consuming 100% CPU.
4. **Secret Theft**: Inspecting container environment variables to capture LLM credentials (`NEBIUS_API_KEY`) or administrative database strings.
5. **Check-then-Use / Poisoning Races**: Modifying shared fixture directories or mutating the Python environment during test execution.

---

## 3. Worker Architecture & Service Decoupling

Under Option C, the public web tier and the execution tier are completely decoupled:

```
┌────────────────────────────────────────────────────────┐
│                   Public Web Tier                      │
│   (FastAPI + React SPA on Render / Cloud Run / VPS)    │
│   - Receives ZIP uploads and specs                     │
│   - Enforces HMAC auth, rate limits, daily token caps  │
│   - Holds NEBIUS_API_KEY for LLM inference             │
│   - NO Docker socket access (no /var/run/docker.sock)  │
└───────────────────────────┬────────────────────────────┘
                            │ Enqueues Signed Manifest
                            │ (HTTPS / Signed Job Queue)
                            ▼
┌────────────────────────────────────────────────────────┐
│                   Worker Broker / Queue                │
│             (Redis / Celery / BullMQ / SQS)            │
│   - Signed job manifest: HMAC-SHA256 signature         │
│   - Manifest contains: job_id, tree_hash, deadline     │
└───────────────────────────┬────────────────────────────┘
                            │ Workers Pull Job
                            ▼
┌────────────────────────────────────────────────────────┐
│             Isolated Worker Execution Pool             │
│           (Separate VM / microVM / Fly Machines)       │
│                                                        │
│   ┌────────────────────────────────────────────────┐   │
│   │ Ephemeral Worker Host (gVisor / Firecracker)   │   │
│   │  - NO access to Nebius API Key                 │   │
│   │  - Strict Network Isolation (network=none)     │   │
│   │  - Read-Only Root File System                  │   │
│   │  - Ephemeral Memory-Backed /out (tmpfs 10MB)   │   │
│   │  - Hard Resource Limits (0.5 CPU, 256MB RAM)   │   │
│   │  - Fixed Pytest Command (pre-baked plugin)     │   │
│   │  - Non-root user (UID 10001)                   │   │
│   └────────────────────────────────────────────────┘   │
└───────────────────────────┬────────────────────────────┘
                            │ Signed Callback: results.json
                            ▼
┌────────────────────────────────────────────────────────┐
│          Web Tier Pipeline Result Ingestion            │
│   - Validates results.json size (<10MB)                │
│   - Integrates TestResults into LangGraph State        │
│   - Runs deterministic engine to assign verdicts       │
└────────────────────────────────────────────────────────┘
```

### Key Architectural Boundaries:
- **Zero Docker Socket Exposure**: The web tier *never* mounts `/var/run/docker.sock`. Exposing the Docker socket to a web-facing process is equivalent to granting root access to the underlying host.
- **Strict One-Way Credential Isolation**: Worker nodes have zero access to `NEBIUS_API_KEY`, database credentials, or administrative secrets. The environment contains only `PATH` and `SPECTRAIL_RESULTS_PATH`.
- **MicroVM / Sandbox Runtime**: Rather than standard runc containers, workers run in **gVisor (`runsc`)** or **AWS Firecracker microVMs**, providing hardware-assisted virtualization or user-space kernel syscall interception.

---

## 4. End-to-End Request and Job Lifecycle

1. **Intake & Verification**:
   - User uploads specification and ZIP archive.
   - Web API performs safe ZIP extraction and computes canonical SHA-256 tree hash.
   - Web API packages the repository into an immutable squashfs or tarball.
2. **Job Manifest Signing**:
   - Web tier signs a job manifest using an asymmetric key pair or internal HMAC secret:
     ```json
     {
       "job_id": "8f1a3b5c-...",
       "tree_hash": "a4f8...",
       "timeout_seconds": 30,
       "manifest_signature": "e3b0c44..."
     }
     ```
3. **Worker Execution**:
   - Worker retrieves manifest and verified repo tarball.
   - Worker initializes an ephemeral sandbox.
   - Pytest executes with the pre-baked `spectrail_plugin.py`.
   - Results are written to a strictly size-capped output volume (`/out/results.json`).
4. **Callback & Result Harvesting**:
   - Worker posts structured `results.json` back to internal callback endpoint.
   - Sandbox is immediately terminated and wiped.
5. **Deterministic Verdict Evaluation**:
   - Web tier ingests `TestResults` and executes the deterministic verdict engine.

---

## 5. Defense-in-Depth Security Controls

| Layer | Implementation Control | Enforcement Mechanism |
|---|---|---|
| **Network** | `--network none` | Zero network interfaces (except loopback `lo`). Egress to internet, LAN, and cloud metadata (`169.254.169.254`) is physically impossible. |
| **Filesystem** | `--read-only` | Root filesystem is mounted read-only. `/tmp` and `/out` are memory-backed `tmpfs` mounts with strict size ceilings (10 MB). |
| **User Privileges** | Non-root (`UID 10001:10001`) | Cannot write to system binaries, cannot bind low ports, cannot access root files. |
| **Linux Capabilities** | `--cap-drop ALL` | Drops all Linux capabilities (including `CAP_SYS_ADMIN`, `CAP_NET_ADMIN`, `CAP_RAW_IO`). |
| **Privilege Escalation** | `no-new-privileges:true` | Prevents `setuid` binaries from gaining elevated privileges. |
| **Syscall Filtering** | gVisor / seccomp profile | Filters and traps dangerous syscalls (e.g., `ptrace`, `bpf`, `sys_chroot`). |
| **Package Installation** | No `pip install` at runtime | Dependencies are strictly pre-baked into the runner image. Tests requiring uninstalled third-party packages fail cleanly rather than downloading code. |
| **Fixed Command** | Non-configurable command | Workers execute only `pytest -p spectrail_plugin --json-report`. The user cannot inject shell arguments or override the entrypoint. |

---

## 6. Resource Quotas and Limits

| Resource | Sandbox Limit | Failure Action |
|---|---|---|
| **CPU Limit** | 0.5 – 1.0 vCPU | Throttled via CFS scheduler quotas |
| **Memory Limit** | 256 MB – 512 MB | OOM-killer immediately terminates process group |
| **Max Process Count (PIDs)** | 100 PIDs | Fork bomb blocked (`EAGAIN: Resource temporarily unavailable`) |
| **Wall-Clock Execution Timeout** | 30.0 seconds | `SIGTERM` followed by immediate `SIGKILL` |
| **Results Payload Size** | 10 MB maximum | Stream reader truncates and flags `OVERSIZED_RESULTS_ERROR` |
| **Max Extracted Repo Size** | 15 MB | Extractor rejects before container provisioning |

---

## 7. Hosting Requirements & Verified Cost Analysis

*Source: Provider documentation verified October 2026.*

### Option 1: PaaS Web Tier + On-Demand MicroVM Workers (Recommended Production Architecture)
- **Web Tier**: Render Starter Web Service ($7/month). 512 MB RAM, 0.5 CPU, always-on, zero cold starts.
- **Worker Tier**: Fly.io Machines / AWS Fargate on-demand:
  - Ephemeral execution machines: $0.000002 per second ($0.007/hour per 512MB machine).
  - 1,000 test runs per month × 15 seconds average = 15,000 compute-seconds = **$0.03/month** worker compute cost.
  - Total System Cost: **~$7.03 – $10.00 / month**.

### Option 2: Dedicated Self-Hosted Linux Virtual Machine (Hetzner / DigitalOcean)
- **Provider**: Hetzner Cloud CX22 (2 vCPU, 4 GB RAM, 40 GB NVMe) or DigitalOcean Basic Droplet ($6 – $12/month).
- **Architecture**: Web tier and local Docker daemon (with gVisor `runsc` runtime) hosted on the same VM.
- **Total System Cost**: **~$6.00 – $12.00 / month** flat rate.

---

## 8. Option C Acceptance Test Verification Checklist

Before enabling public execution of uploaded test suites in Option C, the system must pass these mandatory regression tests:

1. [ ] **Network Egress Blocked**: Untrusted test attempting `urllib.request.urlopen("https://1.1.1.1")` or `curl` immediately raises `URLError` / network unreachable.
2. [ ] **Metadata Service Unreachable**: Attempt to query `http://169.254.169.254/latest/meta-data/` fails immediately.
3. [ ] **Fork Bomb Contained**: Script calling `while True: os.fork()` is halted at 100 PIDs and terminated without affecting other workers.
4. [ ] **Memory Bomb Killed**: Script allocating `b"x" * (1024**3)` is terminated by OOM killer; worker reports `TestResults(executed=False, raw_error="OOM Killed")`.
5. [ ] **Infinite Loop Timeout**: Test with `while True: pass` times out strictly at 30 seconds and process group is SIGKILLed.
6. [ ] **Filesystem Escape Denied**: Test attempting to write to `/etc/shadow` or `/proc/sys` fails with `Read-only file system` or `Permission denied`.
7. [ ] **Secret Environment Absent**: Assert test environment has no `NEBIUS_*`, `SPECTRAIL_*`, or secret keys.
8. [ ] **Oversized Results Rejected**: Test attempting to flood `results.json` beyond 10 MB is truncated and flagged.
9. [ ] **Clean Destruction**: Container filesystem is destroyed immediately after execution; no residual files remain in storage.
10. [ ] **Hosted Demo Refusal**: System verifies that when `SPECTRAIL_DEPLOYMENT_PROFILE=hosted_demo`, uploaded execution remains strictly disabled.
