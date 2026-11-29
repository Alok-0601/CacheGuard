# CacheGuard

## Problem

Semantic cache evaluation for an e-commerce support bot.

## Architecture

```mermaid
flowchart LR
    Query --> Cache
    Cache --> Judge
    Judge --> Response
```

## How to run

Use the virtual environment to run the tests and benchmark.

## Results

holdout: 24 hand-written queries, small sample, illustrative only.

## Errata

See `results/ERRATA.md`.

## Limitations

The benchmark uses synthetic FAQ data and simulated service costs.

## Future work

Add defended cache modes and attack evaluation.

## Design decisions

Cache modes share the same pre-warmed cache until tenant defences are introduced.
