# How quickly does a draft appear?

The Fast model produced its first chunk in a median **167 ms** and completed a short edit in **359 ms**. These are service measurements on one Windows 11 laptop with an Intel Core i5-11300H and 15.8 GiB usable RAM. They exclude startup, selection capture and UI. The video displays individual timings that include UI overhead.

![Median time to first text and full rewrite. Fast took 167 and 359 ms. Balanced took 317 and 782 ms.](media/latency.svg)

| Cached Qwen2.5 model | Runs | First chunk | Full edit | Peak working set |
| --- | ---: | ---: | ---: | ---: |
| [Fast, 398 MB](../benchmarks/phase3-fast.json) | 60 | 167.2 ms | 358.6 ms | 644 MiB |
| [Balanced, 986 MB](../benchmarks/phase3-balanced.json) | 20 | 317.2 ms | 782.2 ms | 1,738 MiB |

Fast repeated 20 prompts three times. Balanced ran the same set once. Both used CPU inference, Q4_K_M weights and a 2,048-token window. Quality was not benchmarked.

## Did the rewrites preserve the details?

The checks look for required terms and a requested transformation. They cannot assess full meaning. For example, asking whether sending a report is necessary can preserve all keywords while changing the request.

| Passed both checks | Earlier settings | Current settings |
| --- | ---: | ---: |
| Fast tuning set | 42/60 | 54/60 |
| Balanced tuning set | 15/20 | 18/20 |
| Fast separate examples | 6/10 | 6/10 |

The independent sample did not show a general improvement. The [full report](phase-3.md) includes failure cases and commands to reproduce these measurements. The [scoring code](../benchmarks/rewrites.py) and raw reports are included so others can change the cases or inspect the outputs.
