# limbex backend protocol v1

The window (`limbex`) starts `python -m limbex.backend [--app-dir DIR]` and talks to it over stdin/stdout:
one UTF-8 JSON object per line. Nothing else is ever written to stdout (logs: `<app_dir>/backend.log`).

- First line from the backend: `{"event":"hello","protocol":1,"engine":"0.3.0","pid":1234}`.
- Request: `{"v":1,"id":7,"method":"catalog.query","params":{...}}`. `v` must be 1.
- Reply: `{"id":7,"result":...}` or `{"id":7,"error":{"code":"...","message":"user-facing text","detail":{...}}}`.
  Replies may arrive out of order; match by `id`.
- Events (no `id`): `job.progress {job,stage,done,total,note}`, `job.log {job,level,text}`,
  `job.done {job,ok,result | error}`.
- Error codes: `bad_request, unknown_method, protocol_mismatch, not_found, game_not_found, cache_empty,
  cache_not_found, cancelled, worker_crashed, stale_bundle, io_error, consent_required, internal`.
- Options may carry `animation: {fps, scale, format}`; a selection item's `anim` limits an export to some actions
  and parameter values (no `anim`: every valid variant).
- Long operations reply `{"job":"j3"}` at once and finish with `job.done`. `job.cancel {job}` stops a job between
  work units and kills its workers after 2 s. Closing stdin makes the backend kill every worker and exit.

## Methods

| method | params | result |
|---|---|---|
| `env.detect` | – | `{game, cache, langs, steam, platform, status, fix}`; status `ok / game_not_found / cache_not_found / cache_empty` |
| `env.set` | `game_dir?, cache_dir?` | same as `env.detect` |
| `env.rescan` | – | `{job}`; job result `{changed, total, entities}`; stages `index`, `entities` |
| `catalog.status` | – | `{bundles, assets, entities:{kind:n}, ready}` |
| `catalog.kinds` | – | `[{kind, name:{en,kr,jp}, count, facets:[{facet, values:[{value, labels, source, count}]}], contents:[{name,label,default}], art_variants, previews}]` |
| `catalog.query` | `kind, filters?:{facet:[values]}, search?` | `[{kind, key, names, rank, facets:{facet:[values]}}]` sorted |
| `entity.detail` | `kind, key` | `{kind, key, names, sort, data, facets:[{facet, value, labels, source}]}` |
| `preview.thumb` | `kind, key, variant?` (`ut1`/`ut3`) | `{file}` (PNG in the app dir) or `{file:null}` |
| `preview.anim` | `kind, key` | `{clips, params, stale}`; a clip: `{name, action?, group, label?, variant?, choice:[…], params:[{name, values, basis, muted, label?, labels, confidence?}], frames:[{t, file, px, py, w, h}], layers:[{front, role?, frames:[{t, on, file, dx, dy, sx, sy, …}]}], effects, audio, events, timelines}` |
| `skin.status` / `skin.extract` | – | `{dir, missing:[...]}` / `{job}` |
| `export.plan` | `selection:[{kind, key, anim?:{actions?, choice?}}], options` | `{items, units, bundles, bundle_bytes, needs_converter, converter, missing, animations:{animations, frames, seconds, unmeasured}}` |
| `export.start` | `selection, options, out_dir?` | `{job}`; result `{written, skipped, failed:[{kind,key,code,message}], manifest, archive, out}`; stages `export`, `place`; errors `not_ready`, `converter_missing`, `io_error` |
| `deps.status` | – | `{vgmstream:{path}\|null, converter:{path, source: download/build/manual/wine, pin}\|null}` |
| `deps.fetch` | `consent` | without consent: error `consent_required` (message = licence notice, detail `{url, pin, sha256}`); with: `{job}`, result `{path}`; errors `checksum_mismatch`, `download_failed` |
| `deps.pick` | `path` | `deps.status` (stores `converter_path`); error `not_found` |
| `config.get` / `config.set` | – / `{values}` | config object |
| `preset.list` / `preset.save` / `preset.delete` | – / `{name, options}` / `{name}` | presets |
| `cache.info` / `cache.clear` | – / `{parts}` | `{dir, parts:{name:bytes}}` |
| `job.cancel` | `job` | bool |
| `shutdown` | – | true, then the backend exits |
