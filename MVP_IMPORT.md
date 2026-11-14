# MVP baseline import

`mvp-baseline.tgz.b64` is a base64-encoded tar.gz of the verified v0.1 MVP
(Khaled Strategic OSINT Platform: FastAPI + SQLite, 11 agents, 55 passing tests).

Restore:

```bash
mkdir -p mvp && base64 -d mvp-baseline.tgz.b64 | tar xz -C mvp
```

It is reference/baseline code for KHALED INTELLIGENCE NEXUS. Once restored and committed
as plain files, delete the .b64 archive.
