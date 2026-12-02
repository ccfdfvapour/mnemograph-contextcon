# MnemoGraph Meko context-layer upgrade

Implemented a Meko REST/MCP adapter with separate Private and Shared Datapacks, durable event sync, conversations, native collective-knowledge promotion, decision traces and persistent SQLite offline replay. REST, chat and HTTP/stdio MCP use the adapter; the temporal engine remains the projection and contradiction resolver.

The React workbench now includes live/local status, independent reviewer attestation, Private-to-Shared promotion, cross-agent shared recall and local/native decision-trace viewers.

- All **116 pytest cases passed**, including all original 81 and 35 Meko cases.
- Production TypeScript/Vite build passed with zero errors or warnings.
- Production desktop/mobile browser checks passed, with no horizontal overflow and zero console errors/warnings in the final session.
- Meko integration was HTTP-mocked against upstream contracts. A provisioned live local/Cloud Meko instance was not available for this Windows validation. Screenshots explicitly show the local fallback.

See [README](README.md) for exact upstream install/start commands, the adapter default 7778 versus upstream 7777 override, configuration and architecture. See [DEMO_SCRIPT](DEMO_SCRIPT.md) for the live judging workflow and [VALIDATION](VALIDATION.md) for evidence and limits.
