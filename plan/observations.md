# Observations

### 2026-12-14: a restart hid the unposted steps of the run before it

CH4SG3U2P1 on the cluster: after `run main restart --time 6975`, `auto show` reported only
6990-7000 as missing on the remote, while `.out` for 5605-6975 (275 steps) had no PLT
anywhere. The post rule looked only at the newest run's window. Fixed on
`fix-auto-messages` (auto.md 13.28).
