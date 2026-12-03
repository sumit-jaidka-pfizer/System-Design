# Latency, Powers of 2 & Capacity Estimation Cheatsheet

## 1. Order-of-Magnitude Examples

Use these examples to compare boundaries such as memory, storage, and network. Measure the path for the workload whose design you are deciding.

| Operation | Latency | Order of Magnitude | Human Scale Analogy ($1\text{ ns} = 1\text{ sec}$) |
| :--- | :--- | :--- | :--- |
| **L1 Cache Reference** | $0.5\text{ ns}$ | Nanoseconds | $0.5\text{ seconds}$ (A heartbeat) |
| **Branch Mispredict** | $5\text{ ns}$ | Nanoseconds | $5\text{ seconds}$ |
| **L2 Cache Reference** | $7\text{ ns}$ | Nanoseconds | $7\text{ seconds}$ |
| **Mutex Lock / Unlock** | $25\text{ ns}$ | Nanoseconds | $25\text{ seconds}$ |
| **Main Memory (RAM) Reference** | $100\text{ ns}$ | Nanoseconds | $1.5\text{ minutes}$ |
| **Compress 1KB with Zstd/LZ4** | $2,000\text{ ns}$ ($2\ \mu\text{s}$) | Microseconds | $33\text{ minutes}$ |
| **NVMe SSD Random Read (4KB)** | $16,000\text{ ns}$ ($16\ \mu\text{s}$) | Microseconds | $4.4\text{ hours}$ |
| **Same-AZ Network Round Trip** | $250,000\text{ ns}$ ($0.25\text{ ms}$) | Sub-Millisecond | $2.9\text{ days}$ |
| **Cross-AZ Network Round Trip (Same Region)** | $1,000,000\text{ ns}$ ($1\text{ ms}$) | Milliseconds | $11.5\text{ days}$ |
| **Read 1 MB Sequentially from NVMe SSD** | $300\ \mu\text{s} - 1\text{ ms}$ | Milliseconds | $3.5 - 11.5\text{ days}$ |
| **HDD Disk Seek (Legacy / Cold Storage)** | $10\text{ ms}$ | Milliseconds | $3.8\text{ months}$ |
| **Cross-Continent RTT (US-East $\leftrightarrow$ EU-West)** | $75\text{ ms}$ | Milliseconds | $2.4\text{ years}$ |
| **Global Opposite RTT (US $\leftrightarrow$ Singapore)** | $180\text{ ms}$ | Milliseconds | $5.7\text{ years}$ |

---

## 2. Powers of 2 & Data Volume Shortcuts

| Power | Bytes (exact) | Binary unit | Similar decimal unit |
| :--- | :--- | :--- | :--- |
| $2^{10}$ | $1{,}024$ | 1 KiB | 1 kB = $10^3$ bytes |
| $2^{20}$ | $1{,}048{,}576$ | 1 MiB | 1 MB = $10^6$ bytes |
| $2^{30}$ | $1{,}073{,}741{,}824$ | 1 GiB | 1 GB = $10^9$ bytes |
| $2^{40}$ | $1{,}099{,}511{,}627{,}776$ | 1 TiB | 1 TB = $10^{12}$ bytes |
| $2^{50}$ | $1{,}125{,}899{,}906{,}842{,}624$ | 1 PiB | 1 PB = $10^{15}$ bytes |

---

## 3. Back-of-the-Envelope Shortcuts

- **Time:** One day is $86{,}400$ seconds, a 30-day month is $2{,}592{,}000$, and a 365-day year is $31{,}536{,}000$.
- **Average and burst rates:** One million requests per day averages about 11.6 requests/s. *If* 20% arrive during one hour, that hour averages about 55.6 requests/s. It does not tell you the peak within that hour.
- **Raw data:** 100 orders/s at 200 bytes each for one day is $100 \times 200 \times 86{,}400 = 1{,}728{,}000{,}000$ bytes, or about 1.73 GB before storage overhead, replication, or expiry.

## 4. Finding a Single-Node Limit

Write down the request mix, record size, expected burst, and what a successful acknowledgment promises. Increase load while recording completions, errors, and latency. Define capacity as the highest tested load that met the chosen latency and error targets for that workload; a product name does not imply a request rate.
