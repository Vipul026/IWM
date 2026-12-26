# IWM$

Private, local-first market intelligence platform. A market intelligence
system that happens to generate trades — it knows when not to trade, and
cannot accidentally trade when it is not safe.

**Status:** Design V2 approved (27 Dec 2026). Phase 1 technical
specification in progress. No implementation, broker connection, or live
trading is authorised yet.

## Documents

- [Design V2 (approved, frozen)](docs/DESIGN_V2.md)
- [Phase 1 Technical Specification](docs/PHASE1_SPEC.md)
- [Contributing & engineering standards](CONTRIBUTING.md)
- [Security policy](SECURITY.md)

## Principles

- Private only, never public. No signals, subscriptions, or data redistribution.
- Local-first and self-hosted wherever practical.
- Capital preservation first; risk layer can veto any model or strategy.
- Paper trading isolated from live execution; live stays disabled until
  separately authorised after empirical validation.
- No guaranteed returns. AI output is probabilistic evidence, not fact.
