# Source provenance

Roundcube Better Threads is an independent plugin, developed with AI
assistance and maintained by Kelly McLellan. The initial public source
release (1.0.0) uses MIT, as selected by the maintainer.

The PHP hooks, subject partition and date-order logic, browser script,
styles, translations and tests were written for this project. They call
Roundcube's installed extension interfaces and IMAP implementation
rather than reproducing or distributing its core code. The grouping
uses server-provided reference and ORDEREDSUBJECT results (RFC 5256)
and validates their intersection. The test fixture links to locally
installed Roundcube and uses external Dovecot, PHP, Python, Selenium
and Firefox components; those components are not bundled.

References:
- Roundcube licensing policy: https://roundcube.net/license/
- Roundcube plugin interface: https://github.com/roundcube/roundcubemail/wiki/Plugin-API
- IMAP threading: https://www.rfc-editor.org/rfc/rfc5256

The pre-publication review examined the source and development history,
dependency boundaries and substantive exact multi-line overlap with
installed Roundcube source. It found no identifiable copied GPL-only
implementation. This review is not a formal legal opinion or a proof
against every possible derivative. Upstream copyright and licence
requirements continue to apply to upstream software.

The public release contains only the reviewed source snapshot,
documentation and synthetic tests, not operational data or private
development history. Contributors must document any reused code and
confirm its licence compatibility before incorporating it.
