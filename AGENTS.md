## Project Configuration

- **Language**: TypeScript
- **Package Manager**: bun
- **Add-ons**: drizzle, prettier, tailwindcss, sveltekit-adapter, mcp

---

You are able to use the Svelte MCP server, where you have access to comprehensive Svelte 5 and SvelteKit documentation. Here's how to use the available tools effectively:

## Available Svelte MCP Tools:

### 1. list-sections

Use this FIRST to discover all available documentation sections. Returns a structured list with titles, use_cases, and paths.
When asked about Svelte or SvelteKit topics, ALWAYS use this tool at the start of the chat to find relevant sections.

### 2. get-documentation

Retrieves full documentation content for specific sections. Accepts single or multiple sections.
After calling the list-sections tool, you MUST analyze the returned documentation sections (especially the use_cases field) and then use the get-documentation tool to fetch ALL documentation sections that are relevant for the user's task.

### 3. svelte-autofixer

Analyzes Svelte code and returns issues and suggestions.
You MUST use this tool whenever writing Svelte code before sending it to the user. Keep calling it until no issues or suggestions are returned.

### 4. playground-link

Generates a Svelte Playground link with the provided code.
After completing the code, ask the user if they want a playground link. Only call this tool after user confirmation and NEVER if code was written to files in their project.

## Flup GitHub workflow

- Issue first, in the repo that owns the work, with exactly one `priority:` label.
- Branch `<type>/<issue#>-<slug>` from `dev`, commit with Conventional Commits, open a draft PR to `dev` with `Closes #N`, and merge only after the `Vercel` check passes.
- Promote with a PR `dev` → `main`, which requires the `Vercel` check and one approval, except PRs merged by Niller2005. A new push dismisses earlier approvals. Organization admins may bypass the `Vercel` check if needed. Agents take the PR path and must not use a bypass, including the approval exemption, unless the user asks for it.
- Cross-repo work: the providing repo owns the issue, labelled `cross-repo` and `consumer: <repo>`; consumers link it as `org/repo#N`.
- The `omp` label is explicit opt-in to the local dispatcher, which reads GitHub issues only. Add it only when the user asks.

### Stacked PRs

Stack dependent changes within one repo (`gh extension install github/gh-stack`); independent changes target `dev` separately.

- One concern per layer. A layer depends only on itself or lower layers. All layers live in the same repo.
- `gh stack init --base dev <branch>` (the default trunk is the default branch), then commit; `gh stack add <branch>` from the top layer for the next one.
- `gh stack submit --auto` pushes and opens draft PRs; then set each body, with `Closes #N`, via `gh pr edit`.
- `gh stack view --short` shows the stack. After changing a lower layer, `gh stack rebase` then `gh stack push`; `gh stack sync` also pulls remote and merge state.
- Merge bottom-up: `gh stack merge <pr> --squash` merges that PR and every layer below it.

## Flup workflow

- Feature PRs target `dev`, the default branch. Release is a PR from `dev` to `main` that requires the `Vercel` check and one approval, except PRs merged by Niller2005. Agents must not use that exemption unless the user asks for it. Never open feature PRs to `main`.
- Start every change from an issue with exactly one `priority:` label. Label it `status: in progress` when work starts.
- Branch as `<type>/<issue#>-<slug>` from `dev`. Commit with Conventional Commits. Open a draft PR to `dev` with `Closes #N`, and merge only after the `Vercel` check passes.
- Secrets are managed outside this repository. Never commit, print, or log secret values, and never set secrets by hand in hosting or CI.
