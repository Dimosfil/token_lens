# OpenCode capture for Token Lens

This optional server plugin records provider exchanges for primary OpenCode V2 model calls. Token Lens pairs a capture with the existing usage event and opens it in **Call details**. The plugin is installed independently of a Pixset release.

## Local installation

Add the plugin directory to the `plugins` array in your personal OpenCode `opencode.jsonc`. Keep your existing entries. Set `directory` to the absolute path configured as `opencode_capture_dir` in Token Lens. For example:

```jsonc
{
  "plugins": [
    {
      "package": "C:/path/to/token-lens/integrations/opencode-capture",
      "options": {
        "directory": "C:/path/to/token-lens/data/opencode-captures"
      }
    }
  ]
}
```

On Windows the usual personal config location is `%USERPROFILE%\.config\opencode\opencode.jsonc`. OpenCode loads the distinct plugin ID `token-lens.opencode-capture`. To disable capture, remove the entry from your personal configuration.

This integration uses the V2 HTTP and native WebSocket hooks. It records full HTTP body text, including streamed SSE, or WebSocket frames for each matched step. The plugin archives body data in the configured directory and leaves authentication headers out. Leave the capture directory in ignored local data, outside shared releases and logs.

Each saved record is attached to the matching OpenCode event when the chat is opened. Capture starts after the plugin loads. It covers primary session calls and uses the existing usage import to populate the chat and call list. Token Lens expires capture files during imports using `raw_log_body_retention_months`, which defaults to the current UTC calendar month. Its detail view applies the same cutoff immediately.
