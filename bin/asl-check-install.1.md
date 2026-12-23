% asl-check-install(1) ASL3 @@HEAD-DEVELOP@@
% Jason McCormick
% April 2025

# NAME
asl-check-install - Display ASL3 installation information for troubleshooting

# SYNOPSIS
usage: `asl-check-install`

# DESCRIPTION
asl-check-install gathers information about an ASL3 installation that
is useful when asking for help. It prints:

* the installed versions of the ASL3-related packages, as reported by
  **asl-show-version**(1)
* any ERROR lines in /var/log/asterisk/messages.log, together with the
  log's Asterisk startup lines so each error can be placed between
  restarts, or a message that there are none

The output can be pasted into a forum post or a GitHub issue.

Run it as root. Without root it prints a warning and may not be able to
read the Asterisk log.

# FILES
/var/log/asterisk/messages.log
: The Asterisk log that is searched for errors

# BUGS
Report bugs to https://github.com/AllStarLink/ASL3/issues

# COPYRIGHT
Copyright (C) 2025 Jason McCormick and AllStarLink
under the terms of the AGPL v3.
