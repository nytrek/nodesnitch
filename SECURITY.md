# Security

Please report problems in private, with the **Report a vulnerability** button of the
[Security tab](https://github.com/nytrek/nodesnitch/security).

These are vulnerabilities:

- Another website, device or user can read or change NodeSnitch's list.
- A password or token ends up written in the list, the terminal or the report.
- NodeSnitch breaks ComfyUI, or changes what an extension does.
- Text that comes from an extension runs as code in the panel.

This is a known limit, described in the [README](README.md#what-it-cannot-see): an extension written to hide from
NodeSnitch can do it, because they share the same Python process. If you find an easy way to hide, a normal issue is fine.
