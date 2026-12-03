# Roundcube Better Threads

Displays the latest message date and unread count on a collapsed conversation.
Unread conversations have a bold sender and subject. By default the newest
message is the first row of each conversation; expand to see the other
messages in descending date order. Expanding restores individual dates.

The repository is named `roundcube-better-threads`; the installed plugin
identifier is `better_threads`. The repository name uses hyphens; the
installed identifier uses underscores to match the PHP class name.

This independent open-source plugin is intended for people and AI
coding/operations agents alike. Its installation and tests use explicit
assumptions rather than relying on knowledge of a particular mail server.

## Status

Version 1.0.0 is the initial public source release. The implementation has been
tested on a live installation (read-only mailbox analysis and owner visual
review) and in disposable integration environments. It has not been
certified for every Roundcube version, skin, browser or IMAP server.

## What it does

- Places recently active conversations at the top when using Arrival date,
  descending, and displays the newest message first within a conversation.
- Separates related emails whose normalized subjects differ without merging
  independent native reference groups just because their subjects match.
- Shows the latest date and unread count on collapsed conversations.
- Retains the original reference-based grouping and reply-tree display
  as independently selectable preferences.
- Optionally highlights conversation sender and subject text in blue,
  preserving standalone message colours and unread/flagged/deleted styling.
- Uses Roundcube's existing mailbox actions, settings and permissions.

For example, replying to "Project planning" with a changed subject
"Meeting arrangements" starts a separate displayed conversation in
subject-sensitive mode. A later "Re: Meeting arrangements" joins that
conversation if it belongs to the same native reference group. No stored
email is rewritten.

## Quick start (after installation)

Select Threads, Arrival date, Descending in the message-list options.
Arrival date uses the IMAP internal date, not the message Date header.
Delayed or incorrectly dated replies can otherwise remain on an old page.
No plugin is needed for sorting. Native Mailbox View preferences can expand
unread threads automatically.

## Requirements and compatibility

Tested on Roundcube 1.6.22, Dovecot 2.4.1 and PHP 8.4, with Firefox,
Elastic and an Elastic child skin. Other versions and browsers are unverified.

The plugin is written in PHP and JavaScript and needs no additional
daemon, database, Composer dependencies or administrative mailbox access.
Subject-sensitive grouping requires the stock Roundcube 1.6 IMAP driver
and suitable server THREAD/SORT capabilities; see Architecture below.

## Installation

1. Download or clone the source into a normal user-owned staging directory.
2. Copy the complete plugin directory into the installation's plugins
   directory under the exact name `better_threads`. In a distribution
   package, check its actual plugin directory and local configuration
   location rather than assuming upstream paths.
3. Preserve the installation's normal ownership and permissions. PHP must
   be able to read the files; the web-server account should not need write
   access to plugin source. Use administrator privileges only where required
   to install files or edit the local configuration.
4. Back up the local Roundcube configuration. Add `'better_threads'` to
   the existing `$config['plugins']` array in the local configuration
   (commonly `config/config.inc.php`). Keep every existing plugin entry.
5. Check PHP syntax and reload all open Roundcube tabs, or sign in again.
   Select Threads, Arrival date, Descending in the message-list options.

For a staged deployment, set the grouping default to `reference` as
described below and opt a test account into subject-sensitive grouping.

## Configuration

The following optional local configuration values are shown with their
plugin defaults. Do not replace the rest of the Roundcube configuration.

```php
$config['better_threads_grouping'] = 'subject';
$config['better_threads_order'] = 'newest';
$config['better_threads_blue_text'] = false;
```

The grouping and message order options are also per-user preferences in
Settings > Preferences > Mailbox View. They respect Roundcube's
`dont_override` setting.

## Architecture

```text
Native reference and subject IMAP THREAD results
                    |
        validated partition intersection
                    |
   Roundcube thread index, counts, sorting, pagination
                    |
         messages_list presentation hook
                    |
      browser activity summary and highlighting
```

The plugin uses Roundcube's existing storage_init and messages_list
extension points. The IMAP connection extension retains the stock
connection behaviour for all commands other than thread refinement.
Reference-only mode uses the original connection. See
[Roundcube's Plugin API](https://github.com/roundcube/roundcubemail/wiki/Plugin-API)
and [RFC 5256](https://www.rfc-editor.org/rfc/rfc5256) for the upstream
interfaces and threading algorithms.

No core file edits or database schema changes are required. Message bodies,
identities, flags and reference headers are never modified by the plugin.
Conversation grouping is refined before Roundcube calculates counts, sorts,
paginates or processes selections. Other IMAP clients are unaffected.

## Conversation grouping

In Settings > Preferences > Mailbox View > Conversation grouping:
- Same subject and related messages (default): a reference-linked thread
  is split when the normalized base subject differs, using the intersection
  of the server's REFS (or REFERENCES) and RFC 5256 ORDEREDSUBJECT results.
  Independent reference groups with identical subjects are never joined.
  On servers without REFS, REFERENCES itself can already join same-subject
  messages; the plugin never creates additional reference links.
- Related messages, even if the subject changes: original native threading.

The first option requires the stock Roundcube 1.6 IMAP driver and server
THREAD=REFS or THREAD=REFERENCES, THREAD=ORDEREDSUBJECT and SORT. If those
capabilities or the stock driver are unavailable, native threading is used.
The original mode remains available regardless of server capabilities.
A server administrator can set `$config['better_threads_grouping'] = 'reference';`
as a local default for a staged rollout; individual preferences override it.
The plugin disables Roundcube's persisted IMAP and message caches for
subject-sensitive requests because those cache keys do not distinguish
grouping modes. Native mode retains the configured caching policy.
No database data or global cache configuration is rewritten by the plugin.

A complete UID snapshot is used for the subject and date requests. For very
large sparse UID sets the original search criteria are reused, still requiring
identical membership. If an expunge or server error makes the partitions
inconsistent, the plugin retries once, then reports an error rather than joining mismatched groups. Refresh
the list after such an error. Very large or fragmented folders may require
additional IMAP work; performance outside the tested environment is unverified.

## Conversation message order

In Settings > Preferences > Mailbox View > Conversation message order:
- Newest first (default): the latest message is the display root, followed
  by earlier messages in a flat chronological group.
- Oldest first (original reply tree): retain native hierarchy within each
  resulting conversation; if different subjects interrupted a chain, project
  onto the surviving same-subject ancestors.

Selecting a collapsed conversation still selects the entire thread for
mailbox actions; expanding allows individual message selection. The new
view requires the current plugin JavaScript; existing open tabs receive the
native order within the chosen grouping until reloaded. Reload all open tabs
after upgrading or changing grouping. Search results, non-date sorts and
incomplete thread metadata retain native presentation within that grouping.
Dates follow the selected
sent/arrival date sort; IMAP internal dates can also reflect imports/copies.
Threads remain folder-local. Original message headers and underlying server
threading are not changed. English labels only.

Optional palette: set `$config['better_threads_blue_text'] = true;` in local
Roundcube configuration to use blue for conversation sender and subject text
in light mode and a lighter blue in dark mode. Standalone messages and
non-threaded lists keep their original skin colours. Flagged/deleted colours and
unread font weights are retained. This palette is off by default for other
installations.

## Security and privacy

No mail corpus, message bodies, credentials or mailbox metadata are
exported or retained by the plugin. Grouping uses IMAP thread/index
responses from the already authenticated account. It does not introduce
another authentication path, cross-account access, privileged service or
background mail operation. Normal user-initiated mailbox actions still
have their normal effects. Tests which move, archive, flag or delete
messages must use isolated synthetic mail.

## Verifying a deployment

First run the tests on a disposable installation. After installing, check
that the existing webmail login works, both grouping and ordering
preferences are visible, and a synthetic mixed-topic thread separates
correctly. Verify that collapsed selections contain only the intended
conversation, and that page counts agree with the displayed groups.
Check dark/light appearance and ordinary list mode. Do not use production
messages to test deletion or other mutations.

## Troubleshooting

- **New replies appear on old pages:** select Arrival date, Descending,
  in message-list options rather than None or Sent date.
- **Topics are still combined:** select Same subject and related messages
  in Mailbox View. Confirm the required IMAP capabilities and stock
  storage driver; unsupported configurations retain native grouping.
- **New settings or ordering are missing:** reload all open tabs or sign
  in again. Check the plugin directory name and enabled plugins array.
  Verify that local configuration has not locked the preference.
- **Grouping could not be refreshed:** refresh the list. If the error
  persists, switch to reference-only grouping and investigate IMAP
  responses, concurrent mailbox changes and server compatibility.
- **Performance problems:** compare with reference-only grouping; very
  large folders and disabled persisted caching can add IMAP work.

## Upgrading and uninstalling

Back up the plugin directory and local configuration before replacing
files. Rerun tests after Roundcube or skin updates. Keep the directory
name unchanged and reload all open tabs. To roll back, restore the prior
plugin directory and only the relevant configuration changes.

To uninstall, remove just `'better_threads'` from the plugins array,
remove its optional configuration entries, and reload/relogin before
removing the plugin directory. Leave unrelated plugins and preferences
untouched. Native Arrival date sorting may remain enabled. There is no
schema migration, and saved plugin preferences are inert when disabled.

Pre-release installations under an earlier plugin identifier must migrate
local configuration and saved preferences to the current identifier before
removing the old installation. Do not install both plugins simultaneously.
Fresh installations do not require this migration.

## Testing

Run `php tests/test.php`, `php tests/order_test.php`, `php tests/subject_test.php`
and `php tests/subject_imap_test.php` for PHP hook, ordering and grouping checks. The integration test uses Debian
13, installed Roundcube, PHP CLI/SQLite, Dovecot IMAP, Python 3, Selenium,
Firefox and geckodriver. Run as an ordinary non-root user. The browser-kit
directory contains `firefox/firefox` and `bin/geckodriver`; Selenium must be
importable and the browser's shared libraries available.

```sh
python3 tests/integration_fixture.py --browser-kit /path/to/browser-kit
# Optional compatible Elastic child skin:
python3 tests/integration_fixture.py --browser-kit /path/to/browser-kit --skin-dir /path/to/child-skin
# Original native reply tree:
python3 tests/integration_fixture.py --browser-kit /path/to/browser-kit --oldest
# Subject-sensitive grouping, persistence, pagination, flags and actions:
python3 tests/integration_fixture.py --browser-kit /path/to/browser-kit --grouping
# Optional native caching policy transition test:
python3 tests/integration_fixture.py --browser-kit /path/to/browser-kit --grouping --cached
# Native automatic expansion of unread threads:
python3 tests/integration_fixture.py --browser-kit /path/to/browser-kit --expand-unread
```

The fixture uses a temporary SQLite database, synthetic messages and isolated
loopback IMAP/web listeners. It checks delayed delivery from page four,
automatic polling, date/count rendering, expand/collapse, read/unread,
branching, competing active threads, movement, narrow layout, list mode,
new login, search and folder isolation. The optional expansion test verifies
automatic expansion on arrival, manual collapse with the correct summary,
and fresh login. The newest-first test also verifies the real saved
order preference, blue palette, exact selection semantics and exact UIDs
remaining after native move/delete actions. The grouping test exercises mixed
subjects, independent same-subject messages, encoded and absent subjects,
exact UID coverage across pages, both preferences, searches, mobile width,
mark/mark-read, archive, move, permanent delete and select-all. Production
mail is not used by the fixture.

## Development and contributions

Bug reports and pull requests are welcome. Include the Roundcube,
PHP, IMAP server, browser and skin versions and a reproducible description.
Use synthetic subjects, message identifiers and email addresses in fixtures.
Do not attach production mail, credentials or unredacted debug logs.

Develop on a branch as an ordinary user. Run the PHP and relevant browser
tests before submitting changes; update this README when behaviour,
requirements, configuration, security or compatibility changes. AI-assisted
contributions are welcome when reviewed, tested and disclosed. Document
the provenance and compatible licence of any reused third-party code.

## Guidance for AI agents

Read this README and the relevant tests before editing. Inspect the
repository state and preserve unrelated work. Do not infer production
paths or credentials. Never test destructive mailbox actions on real
mail. Distinguish unit, disposable integration and production verification
results. Keep this README current, and inspect tracked content and commit
history/metadata for private information before public publication.

## Repository layout

```text
better_threads.php          Plugin hooks and preferences
subject_imap.php             IMAP connection extension
subject_threads.php          Validated partition algorithm
better_threads.js          Browser activity and refresh handling
better_threads.css         Thread summary presentation
mailbox_blue.css            Optional conversation-only colours
localization/               Interface labels
tests/                      PHP and disposable browser integration tests
LICENSE                     MIT licence text
```

## Known limitations

- Tested against the versions listed under Requirements; other
  combinations, particularly Roundcube major upgrades, need validation.
- Conversations are folder-local, not a cross-folder Gmail-style reader.
- Grouping refines server-provided reference partitions; servers using
  REFERENCES rather than REFS can themselves merge same-subject messages.
- Newest-first presentation is flat; the oldest-first option retains the
  surviving native hierarchy. Search and non-date sorts retain native
  presentation within the chosen grouping.
- English interface labels only. Mobile-width browser tests are not
  physical-device tests. Other browsers and large-folder end-to-end
  performance remain unverified.

## Licence and authorship

Maintained by Kelly McLellan. Developed with AI assistance and reviewed
against the documented test suite.

Licensed under the MIT License. See [LICENSE](LICENSE).
This is an independent plugin, not an official Roundcube release.
Roundcube itself and the external test dependencies retain their own
licences. Roundcube's [plugin licensing exception](https://roundcube.net/license/)
allows independent plugins to use other licences. The project uses the
installed Roundcube API, DOM and IMAP result classes without bundling
or modifying Roundcube's implementation. See [PROVENANCE.md](PROVENANCE.md).
