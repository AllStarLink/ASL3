% asl-telemetry(1) ASL3 @@HEAD-DEVELOP@@
% Jason McCormick
% June 2024

# NAME
asl-telemetry - Send anonymous AllStarLink usage data to the AllStarLink project

# SYNOPSIS
usage: `asl-telemetry [-h] [-d] [-c CONFIG] [-u URL]`

# OPTIONS
**-h**
: Show usage and exit.

**-d**
: Display the data that would be sent, and exit without sending it.

**-c** *CONFIG*
: Use an alternate config file; default /etc/asl-telemetry

**-u** *URL*
: Send to a different URL (for development only)

# DESCRIPTION
The following data is anonymously collected from the `asl-telemetry`
process on AllStarLink v3+ servers. The `asl-telemetry` package
will only gather and send data about ASL servers that are configured
to register with allstarlink.org. Private nodes and such are ignored.

* A UUID Version 4 random unique ID
* Asterisk and app\_rpt version information
* List of nodes on the server
* Registration type of each node (HTTP or IAX2)
* Channel type of each node
* Asterisk uptime and reload time
* OS Platform information
* Architecture type
* List of installed packages related to ASL3 (allmon3\*, asl\*)

`asl-telemetry` must run as root. It is normally run once a day by
asl-telemetry.timer. Use `asl-telemetry -d` to see exactly what would
be sent.

# FILES
/etc/asl-telemetry
: Holds the server's random unique ID (ASL\_UUID=)

# BUGS
Report bugs to https://github.com/AllStarLink/ASL3/issues

# COPYRIGHT
Copyright (C) 2024 Jason McCormick and AllStarLink
under the terms of the AGPL v3.
