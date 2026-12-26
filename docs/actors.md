# Running an actor over UDP

The modeled actor and the running actor implement the same [Actor trait](../actors/src/lib.rt).
An `Id` is an index in a model. On a socket, convert from `SocketAddrV4` with
`Id::from(addr)`. The low 48 bits contain the IPv4 address followed by the UDP port in
network byte order, as in Stateright-TL.

## Try the register examples

```sh
tools/build.py examples/{single_copy_register,linearizable_register,lww_register,paxos}
bin/linearizable-register spawn 3000
```

Send one JSON request per UDP datagram to 127.0.0.1. With `nc -u 127.0.0.1 3000`,
enter the first line below and wait for `{"PutOk":1}` before entering the second.
The reply to the second should be `{"GetOk":[2,"X"]}`.

```json
{"Put":[1,"X"]}
{"Get":2}
```

The default port is 3000. `single-copy-register` binds one port. The other three
programs bind three consecutive ports and use the first for the example above.
Paxos decides a single value and answers reads only after a decision. The LWW
example changes its register and local clock randomly and broadcasts updates
among peers. It accepts a state such as `{"value":"A","timestamp":1234,"updater_id":42}`
and sends no client acknowledgments. Stop a server with Ctrl-C. These are loopback
demonstrations without authentication or reliable delivery.

## Run your own model

Pass four codec functions and a vector of `(address, actor)` pairs to
[`sr_actors::spawn`](../actors/src/spawn.rt). All sockets bind before any startup
callback. Each thread receives one whole message per datagram. The calling thread
waits for all workers. `spawn_until` groups the four functions in `UdpCodecs` and
accepts an atomic stop flag. Use `UdpActor::start` with a bound socket and a storage
directory for a single actor. `step(wait)` runs at most one reaction. A zero wait
polls the socket. Expired timers take priority over queued datagrams.

Timer ranges are half open. A fixed or reversed range uses its start. Setting the
same timer replaces its deadline, and cancellation removes it. Choices use a uniform
delay below ten seconds. By default, `spawn`, `spawn_until` and `UdpActor::start`
follow Stateright-TL's UDP scheduling. Each nonempty list schedules a random value.
Choosing that value again resets its deadline, even under a different key. Two
different values under one key can both fire. An empty list leaves pending values
alone.

Use `UdpActor::start_with_choices(socket, actor, codecs, directory, UdpChoices::ByKey)`
or `spawn_until_with_choices(codecs, actors, stop, UdpChoices::ByKey)` to apply the
model's replacement and cancellation rules to a running actor.

`Out::save` encodes a snapshot, writes and syncs a new file, then renames it to
`<ip>:<port>.storage`. The next startup on this address loads it. The threaded
entry points use the current directory. Use a dedicated directory to isolate
different protocols sharing a port. This guards against partial records after a
process crash. It gives no guarantee about power loss or unsaved volatile state.

An invalid received datagram produces `UdpEvent::Discarded`. Errors in local
encoding, sending, saving or restoring stop the worker with an error. The Rust
examples can ignore some of those failures. Panics in Rattle abort the process.

## Inspecting a model snapshot

Each actor's [`Timers`](../actors/src/timers.rt) set exposes `set`, `cancel`,
`cancel_all` and `iter`. A set contains at most one pending timer per name.
[`RandomChoices`](../actors/src/state.rt) stores a map from a decision's string
key to its vector of candidates. A new command replaces the candidates for its
key. An empty list removes the decision. A crash clears both collections.

Only model checking requires ordered messages and timers. The model sorts
pending timeouts by actor and timer, and decisions by actor, key and value
so replay uses stable action indices. Symmetry reduction moves each actor's
timer set intact and renames IDs inside the random choices.

## Validation

`tools/test.py tests/actors` checks the codecs, timers, random choices, loopback
exchange, worker shutdown, recovery from disk and model checks. Run
`tests/actors/udp.py` after building the examples to test their command lines.
With `--reference ../stateright-tl/target/debug/examples` the same test runs against
the original binaries built by `cargo build --examples` in Stateright-TL.
