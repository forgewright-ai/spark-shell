#!/bin/sh
# The dialog's crates as a CycloneDX 1.5 file, from component/Cargo.lock and
# the dialog's target graph and cargo metadata (the licences).
set -eu
cd "$(dirname "$0")/../component/dialog"
target=x86_64-unknown-linux-gnu
# The workspace also builds the bar and pad. Use the features selected for the dialog binary.
tree=$(cargo tree --locked -p spark-dialog --target "$target" --edges normal,build --prefix none --format '{p}')
cargo metadata --locked --format-version 1 --filter-platform "$target" \
    | jq --arg tree "$tree" --arg v "$(sed -n 's/^version = "\(.*\)"$/\1/p' Cargo.toml | head -1)" '
        def license:
          if .license then {licenses: [{expression: (.license | gsub("/"; " OR "))}]}
          else {properties: [{name: "spark-shell:license", value: "NOASSERTION"}]} end;
        ($tree | split("\n") | map(split(" ") | .[0] + "@" + (.[1] | ltrimstr("v"))) | INDEX(.)) as $built
        | (.packages[] | select(.name == "spark-dialog") | license) as $terms
        | {bomFormat: "CycloneDX", specVersion: "1.5", version: 1,
           metadata: {component: ({type: "application", name: "spark-dialog", version: $v} + $terms)},
           components: [.packages[] | select($built[.name + "@" + .version]) | select(.name != "spark-dialog")
             | ({type: "library", name, version} + license +
                (if .source then {purl: ("pkg:cargo/" + .name + "@" + .version)} else {} end))]
           | sort_by(.name)}'
