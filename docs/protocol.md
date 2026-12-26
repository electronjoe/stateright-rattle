# The `stateright/1` protocol

The engines speak the protocol of Stateright Frontends 0.4.0 without changes, so its
[specification](https://github.com/ANRGUSC/stateright-frontends/blob/v0.4.0/PROTOCOL.md) applies here.
In short: the client sends a request on a line of JSON, the engine asks for the row of one state at a time, and
the engine's last line is its report.

| Executable | Backend | Original |
|---|---|---|
| `bin/stateright-engine` | `stateright-tl` | exact graphs, LTL with fairness, CTL* |
| `bin/stateright-upstream` | `stateright` | the fingerprinting checker, for a fragment of LTL |
| `bin/stateright-both` | `both` | runs both and compares them |
| `bin/stateright-history` | | checks recorded histories, one per line |

`SR_TIMEOUT_MS`, `SR_RECORD`, `SR_REPLAY` and `SR_CACHE_ROWS` work as in the original, and recordings can be
exchanged with it.

Differences:

- `stateright-both` runs both checkers in its own process, since Rattle's library can't start another. So a
  deadline ends it with status 124 instead of 1.
- Error messages are worded differently.
- Input that no client sends, and that the original accepts by accident, is refused with status 1: records
  written as arrays, `mode` written as `{"Tlc":null}`, and in an unknown field a lone surrogate or 128 nested
  containers.
- The extra `complete` statistic `certified` counts decisive verdicts confirmed by the
  [kernel](proofs.md), including CTL\*. Inconclusive verdicts and products over budget contribute
  zero. A rejected certificate produces an error.
