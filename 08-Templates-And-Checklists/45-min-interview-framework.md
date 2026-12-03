# The 45-Minute Staff+ System Design Interview Framework

Practice this untimed on the small orders service first. Start with the simplest design that can keep the stated promises.

## Phase 1: Requirements & Scope (Minutes 0–5)
1. **Functional Requirements (FRs)**: Top 3–4 core user actions ("Users can post X, view Y"). Explicitly state what is *out of scope*.
2. **Non-Functional Requirements (NFRs)**:
   - **Scale**: DAU, Peak QPS, Read:Write ratio.
   - **Latency**: e.g., $p99 < 200\text{ms}$ for reads.
   - **Correctness During Failure**: If replicas cannot talk, which reads may be stale and which writes should fail rather than risk a bad result? State the guarantee for each relevant operation.
   - **Durability**: What acknowledged data must survive, and which failures must it survive?

## Phase 2: Back-of-the-Envelope Estimations (Minutes 5–8)
- **Average QPS**: $\text{Daily requests} / 86{,}400$. Estimate the peak separately from an observed or stated burst pattern.
- **Raw storage (365 days)**: $\text{Average writes/sec} \times 31{,}536{,}000 \times \text{Bytes/write}$. This assumes no expiry or deletion; account for indexes, copies, and other overhead separately.
- *Rule*: Only calculate numbers that directly influence an architectural decision (e.g., "Do we need sharding?" or "Will the working set fit in Redis RAM?").

## Phase 3: API Contract & Core Data Model (Minutes 8–15)
- Define the main requests and responses, including input, errors, and what happens if a client tries again. Add pagination and authentication when the requirements call for them.
- Sketch the records, keys, constraints, and main queries. Choose storage by what needs to be shared, preserved, or looked up, not by a default product list.

## Phase 4: High-Level Architecture (Minutes 15–25)
- Draw the read and write paths using ` ```mermaid `. Start with a client and one service; add storage if records must be shared or survive a restart.
- For every additional component, name the requirement the simpler design cannot meet and one cost or failure it introduces.

## Phase 5: Deep Dive, Bottlenecks & Failure Modes (Minutes 25–42)
1. Pick a likely bottleneck or failure and explain how you would detect it.
2. Compare one change against the baseline. Explain what happens to latency, cost, or correctness when that condition occurs.
3. State what you would measure next to confirm the decision, including signs that the change made things worse.

## Phase 6: Summary (Minutes 42–45)
Restate the promise, the key trade-off, and the next test. Call out the assumption most likely to change the design.
