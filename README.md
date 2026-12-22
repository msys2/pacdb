# pacdb

Pure-Python module to parse and read pacman sync databases

## More info

TODO: add

## Development

### Requirements

* Python 3.14+
* uv 0.14+
* prek 0.6+

### Setup pre-commit hooks

You can install hooks to automatically run the validation checks:

```shell
prek install
```

### Install dependencies

This will install project's dependencies

```bash
uv sync
```

### Basic workflow

```bash
# Run pre-commit checks for changed files
prek

# Run all pre-commit checks
prek --all-files

# Run format
uv run ruff format --check .

# Run lint
uv run ruff check .

# Run typecheck
uv run ty check

# Run tests
uv run pytest
```

### Building

Build both sdist and wheel package:

```bash
uv run build
```

The output will be in the `dist/` directory.
