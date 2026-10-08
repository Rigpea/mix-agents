# Patterns of Distributed Systems (Unmesh Joshi; catalog hosted at martinfowler.com) — notes, read 2026-10-07

Source: https://martinfowler.com/articles/patterns-of-distributed-systems/ . Copyright: page footer "© Martin Fowler"; the
catalog accompanies the book "Patterns of Distributed Systems" (Unmesh Joshi, O'Reilly, 2023). Not copied. Pattern names
below with one-line gists in our own words; the planner names a pattern when a design needs it and the ADR justifies it.

Durability and logs: Write-Ahead Log (append every change before applying it, for durability and recovery); Segmented Log
(split the log into files for easy truncation); Low-Water Mark (the point below which log entries may be discarded);
High-Water Mark (the point up to which entries are safely replicated); Replicated Log (replicate the log to keep nodes in
the same state).
Coordination: Leader and Followers (one coordinator orders writes); Majority Quorum (decide with more than half to avoid
split brain); Paxos (two-phase consensus that stays safe through disconnections); Two-Phase Commit (atomic update across
nodes); Consistent Core (a small strongly consistent cluster coordinates a larger one); Emergent Leader (oldest node leads
without an election); Lease (time-bound ownership that must be renewed); Generation Clock (a monotonically increasing
epoch marks each leader term); HeartBeat (periodic liveness messages); Gossip Dissemination (information spreads via random
peers); State Watch (clients are notified when a value changes).
Time and versions: Lamport Clock (logical ordering across nodes); Hybrid Clock (wall-clock plus logical counter);
Clock-Bound Wait (wait out clock uncertainty before reads/writes); Version Vector (per-node counters detect concurrent
updates); Versioned Value (keep versions for historical reads).
Partitioning and reads: Fixed Partitions (partition count stays stable as nodes change); Key-Range Partitions (sorted ranges
for range queries); Follower Reads (serve reads from followers).
Requests: Idempotent Receiver (unique request ids so retries are ignored); Request Batch (combine requests); Request Pipeline
(send without waiting); Request Waiting List (park requests until a condition holds); Single-Socket Channel (one connection
keeps ordering); Singular Update Queue (one thread applies updates).
