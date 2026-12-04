# The dcode command, set up by [project.scripts] in pyproject.toml.
#
#   dcode                  start a chat in the current folder
#   dcode stats [options]  summarise past sessions (see dcode stats --help)
import sys

USAGE = """usage: dcode [stats [--by {session,model}] [--last N]]

  dcode         start a chat in the current folder
  dcode stats   summarise token usage and agent performance from past sessions"""


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv

    # each command imports only what it needs, so dcode stats starts fast
    if args[:1] == ['stats']:
        from . import stats
        stats.main(args[1:])
    elif args[:1] in (['-h'], ['--help']):
        print(USAGE)
    elif args:
        print(f"dcode: unknown command '{args[0]}'\n\n{USAGE}", file=sys.stderr)
        sys.exit(2)
    else:
        from . import agent
        agent.main()
