---
name: markitdown-web-to-markdown
description: Convert web pages or URL content into clean Markdown files by using the markitdown CLI. Use this skill whenever the user asks to turn a web page into Markdown, scrape an article into .md, export URL content as Markdown, or automate webpage-to-markdown conversion with markitdown.
---

# MarkItDown Web To Markdown

Use this skill to run a repeatable workflow for converting one or more web pages into Markdown documents with the `markitdown` CLI.

## When to use

Use this workflow when requests include:
- "convert this web page to markdown"
- "turn URL into .md"
- "extract article as markdown"
- "batch convert URLs to markdown"
- "use markitdown cli"

## Inputs to collect

Collect these before running commands:
- Target URL (or URL list)
- Output path (default: `docs/`)
- Output filename strategy (slug, explicit name, or timestamp)
- Whether to keep one file per URL or combine into one file

If any input is missing, infer reasonable defaults and state them.

## Standard workflow

1. Validate prerequisites.
2. Prepare output directory.
3. Convert URL to Markdown with `markitdown`.
4. Verify file exists and has non-empty content.
5. Optionally post-process (title header, source URL footer, cleanup).

## Commands (PowerShell)

### 1) Check CLI availability

```powershell
markitdown --help
```

If not installed, install with one of:

```powershell
uv tool install markitdown
```

```powershell
python -m pip install markitdown
```

### 2) Create output directory

```powershell
New-Item -ItemType Directory -Force -Path docs | Out-Null
```

### 3) Convert a single URL

```powershell
markitdown "https://example.com/article" > "docs/example-article.md"
```

### 4) Quick validation

```powershell
Test-Path "docs/example-article.md"
Get-Content "docs/example-article.md" -TotalCount 20
```

## Batch conversion pattern

Use this when the user provides multiple URLs.

```powershell
$urls = @(
  "https://example.com/page-1",
  "https://example.com/page-2"
)

New-Item -ItemType Directory -Force -Path docs | Out-Null

foreach ($url in $urls) {
  $slug = ($url -replace "^https?://", "" -replace "[^a-zA-Z0-9]+", "-").Trim("-").ToLower()
  $outFile = "docs/$slug.md"
  markitdown $url > $outFile
}
```

## Optional post-processing

Add a source line if the user wants traceability.

```powershell
$source = "Source: https://example.com/article"
$content = Get-Content "docs/example-article.md" -Raw
"$content`n`n---`n$source" | Set-Content "docs/example-article.md"
```

## Error handling checklist

If conversion fails:
- Re-run with the exact URL and capture stderr.
- Verify network access and URL correctness.
- Try a simpler public page to isolate CLI vs site issue.
- If the site blocks bots or requires auth, ask for alternative source or credentials flow.

## Output contract

When done, always report:
- Input URL(s)
- Output file path(s)
- Whether conversion succeeded
- Any limitations (missing sections, blocked content, auth walls)

## Example user request mapping

Example 1
Input: "Convert https://example.com/blog/post to markdown"
Output behavior: create `docs/example-com-blog-post.md` and summarize result.

Example 2
Input: "Use markitdown to turn these 5 URLs into markdown files"
Output behavior: run batch pattern, create one file per URL, return file list and status.
