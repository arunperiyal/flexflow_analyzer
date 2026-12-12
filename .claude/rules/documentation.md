# Documentation guidelines

- Every public module, class and function has a docstring: what it does, its
  arguments, what it returns and what it raises.
- `README.md` says what the package is for, how to install it and the shortest
  useful example; longer usage goes in `docs/`.
- A change to a public interface updates its docstring and the README in the same
  commit, and adds or changes a test.
- Write plain, direct English; explain why, not only what.
