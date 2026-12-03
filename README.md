# Optical Network Test Automation Lab – DWDM and ROADM Simulation

An independent Python-based optical transport network simulator and automated testing framework that models a three-node DWDM and ROADM optical network (`NODE-A` → `NODE-B` → `NODE-C`) with REST APIs and end-to-end Pytest automation.

> **Disclaimer:** This is an independent software simulation project built for learning, software architecture demonstration, and automated API/functional testing practice. It does **not** integrate with real Cisco equipment, physical optical hardware, or live optical measurements. All wavelengths, optical power levels (dBm), OSNR values (dB), and thresholds are illustrative simulator assumptions configured in `config/network_config.json`.

---

## 1. Project Overview

The simulator models a three-node optical transport topology:

- **`NODE-A` (DWDM Transmitter):** Originates optical channels onto `LINK-A-B`.
- **`NODE-B` (ROADM Node):** Performs optical **ADD**, **DROP**, and **PASS-THROUGH** wavelength switching between `LINK-A-B` and `LINK-B-C`.
- **`NODE-C` (DWDM Receiver):** Terminates optical channels arriving via `LINK-B-C`.

Key capabilities:
- **Wavelength Provisioning:** Provision, list, check availability, and remove optical channels with constrained link-level wavelength uniqueness.
- **ROADM Operations:** Add local channels at `NODE-B`, drop incoming channels at `NODE-B` (freeing downstream wavelength capacity), and pass wavelengths transparently through `NODE-B`.
- **Optical Signal Monitoring:** Simulated input power (dBm), output power (dBm), OSNR (dB), and configurable threshold evaluation.
- **Fault Injection & Recovery:** Fibre cut simulation (`LOS` alarm generation, link `DOWN`, channel `DOWN`), low optical power, degraded OSNR, signal loss, and automated recovery upon restoration.
- **API Authentication & Validation:** `X-API-Key` header enforcement on protected endpoints and structured Pydantic/domain JSON error responses.
- **Test Reporting:** Self-contained HTML reports (`reports/test_report.html`) and structured execution logs (`logs/simulator.log`).

---

## 2. System Architecture

```mermaid
flowchart TB
    subgraph L1["Layer 1: Test Automation Framework (Pytest + Requests)"]
        T1["tests/conftest.py (Live Uvicorn Server + ApiClient + Reset Fixture)"]
        T2["Test Suites: Provisioning | ROADM | Monitoring | Faults | Recovery | Auth/Errors"]
        T3["reports/test_report.html (pytest-html)"]
        T1 --> T2 --> T3
    end

    subgraph L2["Layer 2: REST API Communication (FastAPI + Pydantic + Auth)"]
        A1["app/main.py (App Factory + Exception Handlers)"]
        A2["app/api/auth.py (X-API-Key Verification)"]
        A3["app/api/routes.py (Health, Devices, Channels, ROADM, Monitoring, Faults, Alarms)"]
        A1 --> A2 --> A3
    end

    subgraph L3["Layer 3: Optical Network Simulator (Services + State + Config)"]
        S1["ProvisioningService"]
        S2["RoadmService"]
        S3["MonitoringService"]
        S4["FaultManagerService"]
        ST["OpticalNetworkState (NODE-A -> LINK-A-B -> NODE-B -> LINK-B-C -> NODE-C)"]
        CFG["config/network_config.json + logs/simulator.log"]
        S1 & S2 & S3 & S4 --> ST
        ST --> CFG
    end

    T2 -->|HTTP JSON via requests| A3
    A3 --> S1 & S2 & S3 & S4
```

---

## 3. Technology Stack

- **Python 3.11+** (verified on Python 3.14.4)
- **FastAPI** + **Uvicorn** for simulated device REST APIs
- **Pydantic** for request validation and typed data models
- **Pytest** + **Requests** for HTTP-based automated testing
- **pytest-html** for self-contained HTML test reports
- **Python `logging`** for structured file and console logs
- **JSON** (`config/network_config.json`, `tests/test_data.json`) for configuration and test data

---

## 4. Folder Structure

```text
optical-network-test-lab/
├── app/
│   ├── __init__.py
│   ├── main.py                        # FastAPI entrypoint & global exception handlers
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py                  # JSON configuration loader & Pydantic config models
│   │   ├── exceptions.py              # Domain exceptions mapped to HTTP status codes
│   │   └── logging_config.py          # Structured logging to console and logs/simulator.log
│   ├── models/
│   │   ├── __init__.py
│   │   ├── device.py                  # OpticalDevice, OpticalLink, statuses
│   │   ├── channel.py                 # OpticalChannel, requests, ROADM & fault enums
│   │   └── alarm.py                   # Alarm, AlarmType, AlarmSeverity, AlarmStatus
│   ├── services/
│   │   ├── __init__.py
│   │   ├── network_state.py           # Thread-safe simulator state, topology & alarm store
│   │   ├── provisioning.py            # Wavelength validation, provisioning & removal
│   │   ├── roadm.py                   # ROADM add, drop, pass-through & routing checks
│   │   ├── monitoring.py              # Power (dBm), OSNR (dB) & threshold evaluation
│   │   └── fault_manager.py           # Fibre cuts, signal faults, alarms & recovery
│   └── api/
│       ├── __init__.py
│       ├── auth.py                    # X-API-Key dependency
│       └── routes.py                  # REST API route definitions
├── tests/
│   ├── __init__.py
│   ├── test_data.json                 # Parameterized test datasets
│   ├── conftest.py                    # Session live Uvicorn server & per-test reset fixtures
│   ├── test_provisioning.py           # Cases 1–5, 17
│   ├── test_roadm.py                  # Cases 6–9
│   ├── test_monitoring.py             # Cases 10–12
│   ├── test_fault_injection.py        # Cases 13, 14, 18
│   ├── test_recovery.py               # Cases 15, 16
│   └── test_api_security_and_errors.py# Cases 19, 20
├── config/
│   └── network_config.json            # Illustrative nodes, links, wavelengths & thresholds
├── logs/
│   └── simulator.log                  # Generated at runtime
├── reports/
│   └── test_report.html               # Generated by pytest-html
├── pytest.ini
├── requirements.txt
├── .gitignore
└── README.md
```

---

## 5. Installation Instructions (Windows PowerShell)

```powershell
cd "c:\Users\ragha\OneDrive\Documents\projectantigravity\optical-network-test-lab"

# Create virtual environment
python -m venv .venv

# Install dependencies inside .venv
.\.venv\Scripts\pip install -r requirements.txt
```

---

## 6. How to Start the Simulator (Windows PowerShell)

```powershell
cd "c:\Users\ragha\OneDrive\Documents\projectantigravity\optical-network-test-lab"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Interactive Swagger UI will be available at `http://127.0.0.1:8000/docs`.

---

## 7. How to Run Automated Tests & View HTML Report

`pytest.ini` is pre-configured to generate a self-contained HTML report at `reports/test_report.html`.

```powershell
cd "c:\Users\ragha\OneDrive\Documents\projectantigravity\optical-network-test-lab"
.\.venv\Scripts\pytest
```

To open the generated HTML report in your default browser:

```powershell
Start-Process ".\reports\test_report.html"
```

---

## 8. API Documentation & Sample Requests

All endpoints except `GET /health` require the header:
`X-API-Key: optical-lab-dev-key` (configurable in `config/network_config.json`).

### Endpoints Summary

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Public health check and topology counts |
| `GET` | `/devices` | List all nodes and fibre links |
| `GET` | `/devices/{device_id}/status` | Operational status and connected links for a device |
| `POST` | `/channels/provision` | Provision a DWDM wavelength channel |
| `DELETE` | `/channels/{channel_id}` | Remove a provisioned channel |
| `GET` | `/channels` | List all provisioned channels |
| `GET` | `/channels/availability` | Check wavelength availability along a path |
| `GET` | `/monitoring/{device_id}` | Optical power (dBm), OSNR (dB), and threshold flags |
| `POST` | `/roadm/add` | ROADM add wavelength at `NODE-B` onto `LINK-B-C` |
| `POST` | `/roadm/drop` | ROADM drop wavelength at `NODE-B` from `LINK-A-B` |
| `POST` | `/roadm/pass-through` | ROADM pass-through from `LINK-A-B` to `LINK-B-C` |
| `POST` | `/faults/disconnect/{link_id}` | Simulate fibre disconnection and raise `LOS` alarm |
| `POST` | `/faults/restore/{link_id}` | Restore fibre link, clear `LOS`, and re-evaluate channels |
| `POST` | `/faults/degrade` | Inject `LOW_POWER`, `DEGRADED_OSNR`, or `SIGNAL_LOSS` |
| `POST` | `/faults/clear/{channel_id}` | Clear channel-level signal degradation faults |
| `GET` | `/alarms` | List all or active-only (`?active_only=true`) alarms |
| `POST` | `/simulator/reset` | Reset simulator state to clean baseline |

### Sample PowerShell API Requests

```powershell
$headers = @{
    "X-API-Key"    = "optical-lab-dev-key"
    "Content-Type" = "application/json"
}

# 1. Health Check (no auth required)
Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -Method Get

# 2. Provision Wavelength Channel (NODE-A -> NODE-C)
$body = @{
    channel_id       = "CH-01"
    wavelength_nm    = 1550.12
    source_node      = "NODE-A"
    destination_node = "NODE-C"
} | ConvertTo-Json
Invoke-RestMethod -Uri "http://127.0.0.1:8000/channels/provision" -Method Post -Headers $headers -Body $body

# 3. Check Optical Monitoring at Node C
Invoke-RestMethod -Uri "http://127.0.0.1:8000/monitoring/NODE-C" -Method Get -Headers $headers

# 4. Simulate Fibre Cut on LINK-A-B
Invoke-RestMethod -Uri "http://127.0.0.1:8000/faults/disconnect/LINK-A-B" -Method Post -Headers $headers

# 5. View Active Alarms
Invoke-RestMethod -Uri "http://127.0.0.1:8000/alarms?active_only=true" -Method Get -Headers $headers

# 6. Restore Fibre Link
Invoke-RestMethod -Uri "http://127.0.0.1:8000/faults/restore/LINK-A-B" -Method Post -Headers $headers
```

### Example JSON Response (`GET /health`)

```json
{
  "status": "healthy",
  "simulator": "Optical Network Test Automation Lab - DWDM and ROADM Simulation",
  "version": "1.0.0",
  "timestamp": "2026-12-01T05:25:50.750014+00:00",
  "devices_count": 3,
  "links_count": 2,
  "active_channels_count": 0
}
```

---

## 9. Example Test Execution Output

```text
============================= test session starts =============================
platform win32 -- Python 3.14.4, pytest-8.4.2, pluggy-1.7.0 -- ...\optical-network-test-lab\.venv\Scripts\python.exe
rootdir: ...\optical-network-test-lab
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.16.0, html-4.2.0, metadata-3.1.1
collecting ... collected 25 items

tests/test_api_security_and_errors.py::test_api_authentication_validation PASSED [  4%]
tests/test_api_security_and_errors.py::test_api_error_handling PASSED    [  8%]
tests/test_fault_injection.py::test_fibre_disconnection_and_los_alarm_generation PASSED [ 12%]
tests/test_fault_injection.py::test_independent_channel_failure_by_link_and_signal PASSED [ 16%]
tests/test_monitoring.py::test_optical_power_within_configured_limits PASSED [ 20%]
tests/test_monitoring.py::test_optical_power_boundary_and_outside_limits PASSED [ 24%]
tests/test_monitoring.py::test_osnr_validation PASSED                    [ 28%]
tests/test_provisioning.py::test_successful_wavelength_provisioning PASSED [ 32%]
tests/test_provisioning.py::test_duplicate_wavelength_rejection PASSED   [ 36%]
tests/test_provisioning.py::test_invalid_wavelength_configuration[1310.0] PASSED [ 40%]
tests/test_provisioning.py::test_invalid_wavelength_configuration[1549.99] PASSED [ 44%]
tests/test_provisioning.py::test_invalid_wavelength_configuration[1560.61] PASSED [ 48%]
tests/test_provisioning.py::test_invalid_wavelength_configuration[1625.0] PASSED [ 52%]
tests/test_provisioning.py::test_successful_wavelength_removal PASSED    [ 56%]
tests/test_provisioning.py::test_removal_of_non_existent_wavelength PASSED [ 60%]
tests/test_provisioning.py::test_multiple_channel_provisioning PASSED    [ 64%]
tests/test_recovery.py::test_fibre_restoration_and_channel_recovery PASSED [ 68%]
tests/test_recovery.py::test_partial_restoration_keeps_multihop_channel_down_until_all_links_up PASSED [ 72%]
tests/test_roadm.py::test_roadm_add_operation PASSED                     [ 76%]
tests/test_roadm.py::test_roadm_drop_operation PASSED                    [ 80%]
tests/test_roadm.py::test_roadm_pass_through_operation PASSED            [ 84%]
tests/test_roadm.py::test_invalid_wavelength_routing[case0] PASSED       [ 88%]
tests/test_roadm.py::test_invalid_wavelength_routing[case1] PASSED       [ 92%]
tests/test_roadm.py::test_invalid_wavelength_routing[case2] PASSED       [ 96%]
tests/test_roadm.py::test_invalid_wavelength_routing[case3] PASSED       [100%]

- Generated html report: file:///.../optical-network-test-lab/reports/test_report.html -
============================= 25 passed in 1.91s ==============================
```

---

## 10. Known Limitations

1. **In-Memory State:** Simulator state is held in memory (`OpticalNetworkState`) and resets when the server restarts (by design for fast, repeatable test execution).
2. **Fixed Linear Topology:** Models a unidirectional 3-node topology (`NODE-A` → `NODE-B` → `NODE-C`) rather than arbitrary mesh topologies or bidirectional protection rings (e.g., 1+1 APS).
3. **Simplified Optical Physics:** Power and OSNR calculations use deterministic illustrative formulas rather than nonlinear fibre impairments (chromatic dispersion, PMD, FWM, ASE noise accumulation across cascaded EDFAs).
4. **REST-Only Management:** Exposes HTTP/JSON endpoints instead of real optical control-plane protocols such as NETCONF/YANG, gNMI, SNMP, or TL1.

---

## 11. How This Simulation Differs from Real Optical Equipment Testing

| Aspect | This Software Simulation | Real Optical Network Testing |
| :--- | :--- | :--- |
| **Control Interface** | FastAPI REST JSON endpoints with `X-API-Key` | NETCONF/YANG (e.g., OpenConfig/OpenROADM), gNMI, TL1, SNMP, or vendor CLI |
| **Physical Layer** | Deterministic arithmetic from `network_config.json` | Real laser transceivers, WSS modules, EDFAs, dispersion compensation, physical fibre spools |
| **Optical Telemetry** | Synthetic dBm & dB values stored in Python objects | Hardware photodiodes, Optical Spectrum Analyzers (OSAs), OTDRs, FEC BER counters |
| **Fault Injection** | API calls updating link/channel state | Physical fibre attenuators, optical switches, patch-cord pulls, laser shutdowns |
| **Timing & Convergence** | Synchronous/instant state transitions | Hardware laser warm-up, WSS switching latency, EDFA transient gain stabilization, protection switchover (<50 ms) |
