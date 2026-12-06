# test/lang_fixture.sh -- src/lang.sh alone, for the suite: the words without the rest of the program
# reads: REPO (the caller sets it), SPARK_LANG, HOME
: "${REPO:?}"
STATE_DIR=${XDG_STATE_HOME:-$HOME/.local/state}/spark-shell
CONFIG=${XDG_CONFIG_HOME:-$HOME/.config}/spark-shell/config
mkdir_private() { [ -d "$1" ] || mkdir -p "$1"; }
. "$REPO/src/lang.sh"
lang_init
