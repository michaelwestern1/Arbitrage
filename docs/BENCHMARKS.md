# Reproducible cache microbenchmark

Run from the project root:

```bash
python scripts/benchmark_cache.py --records 60000 --rounds 7 --output benchmark.json
```

The script creates six synthetic batches totaling 60,000 immutable rows. It primes the snapshot serialization cache, changes summary metadata, alternates operation order and measures full atomic JSON serialization versus cached row serialization. Both writers perform an atomic replacement and `fsync`. Every iteration verifies that both output files decode to exactly the same data. A separate timing measures the cache expiry-boundary function. Temporary files are cleaned up; no network calls, live price data or credentials are involved.

## Sample run

Python 3.13.5, Linux x86-64, 7 measured iterations, 8,978,261-byte serialized snapshot.

| Component | Median |
| --- | ---: |
| Full atomic JSON serialization | 65.483 ms |
| Warm snapshot writer | 9.357 ms |
| Expiry-boundary calculation | 8.782 ms |

The warm writer took **85.7% less time** than full serialization in this synthetic unchanged-row workload. This is not a measurement of total scan speed, fresh-row ingestion, live Render performance, or the comparison engine. Disk, CPU, memory and record distribution affect results. The raw timings and environment are in [benchmark-sample.json](benchmark-sample.json).

The same benchmark runs in CI and uploads its JSON output for inspection. No fixed latency assertion is used because shared CI runners vary.
