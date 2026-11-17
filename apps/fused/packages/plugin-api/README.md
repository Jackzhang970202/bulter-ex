# @knowlens-dev/plugin-api

Type definitions for KnowLens plugin extensions. The package has types only; it has no runtime code.

KnowLens 插件扩展代码用的类型包。只有类型，没有运行时代码。

## Install

```sh
npm install --save-dev @knowlens-dev/plugin-api
```

## Entries

| Import                              | Types                                                        |
| ----------------------------------- | ------------------------------------------------------------ |
| `@knowlens-dev/plugin-api`             | `ExtensionContext`, `Disposable`, scopes, views, error codes |
| `@knowlens-dev/plugin-api/manifest`    | The manifest `extension` key, slots, grants                  |
| `@knowlens-dev/plugin-api/sessions`    | Session projection, session action inputs and results        |
| `@knowlens-dev/plugin-api/protocol-v4` | Conversation rows, context composition, generation metrics   |

```ts
import type { ExtensionContext } from "@knowlens-dev/plugin-api";

export function activate(ctx: ExtensionContext): void {
  ctx.commands.register("hello", () => ctx.log.info("hello"));
}
```

Use `import type` only. The package has no JavaScript.

## Versions

The package version is the plugin API version of KnowLens. Set `extension.engines.knowlens` in the plugin manifest to the version you build against, for example `"^1.4.0"`.

- A new capability or a new optional field raises the minor version.
- A removed capability or a changed meaning raises the major version.
- KnowLens loads an extension only when its plugin API version satisfies `engines.knowlens`.

插件清单的 `extension.engines.knowlens` 写你构建时用的版本，例如 `"^1.4.0"`。KnowLens 的插件 API 版本满足这个范围时才加载扩展。
