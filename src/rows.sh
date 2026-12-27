# shellcheck extended-analysis=false
# --- rows: a section as an MCP server on stdio
# sets: PROVIDE_CLIENT PROVIDE_DIALOG_SECTIONS PROVIDE_DIALOG_TOOLS PROVIDE_LINE_MAX PROVIDE_PROTOCOL PROVIDE_SECTIONS PROVIDE_SECTIONS_OLD PROVIDE_TOOLS ROW_KINDS SCRUB_AWK SCRUB_JQ SCRUB_UNSEEN
# reads: ANIMATION_NAMES BAR_ENUM_MODULES BAR_ENUM_MOVES BAR_ENUM_SETTINGS KEPT_LAYOUTS LANG_NOW LANG_POINT LAYOUTS_DIR LAYOUT_LAST OS PANEL_CROSS PANEL_DOT PANEL_GO PANEL_RING PANEL_SEP PANEL_TICK POINTER_SPEEDS REPO ROOT SCREEN_CALLED_JQ TAB TERM_PALETTE_FORMATS THUMB_DIR TMP US WALL_MEDIA_TYPES WALL_TYPES
# a section as an MCP server on stdio, JSON-RPC a line. Every JSON value
# is built by jq with --arg, every request is parsed by jq; a method or a
# tool name is matched by case, never run as a name
PROVIDE_PROTOCOL=2025-06-18
PROVIDE_SECTIONS="wired wifi vpn firewall bluetooth printers scanners output microphone media clock theme window display keyboard mouse touchpad notifications storage power passwords accounts notes reminders bar home language layout apps system about undo files"   # every panel section but spark, and files
PROVIDE_DIALOG_SECTIONS=clipboard   # the dialog's pages alone: never on spark's MCP list, so no model is offered one (A4)
PROVIDE_DIALOG_TOOLS='clipboard_copy clipboard_remove clipboard_clear clipboard_restore files_job files_job_stop theme_online theme_keep theme_let_go theme_job theme_job_stop theme_device'   # their steps, a person's each
PROVIDE_SECTIONS_OLD='tools pointer out mic lan bt bat'   # the names a section had before: tools is system since v0.153, pointer is mouse and touchpad since v0.169, out and mic are output and microphone since v0.238, lan and bt are wired and bluetooth since group three, bat a group on power since group four. A line spark's MCP list holds under one is ours to take off
PROVIDE_LINE_MAX=65536    # a request longer than this is refused whole
PROVIDE_TOOLS="language_use firewall_read firewall_enable firewall_disable firewall_defaults firewall_rule firewall_remove_rule firewall_confirm firewall_cancel firewall_undo firewall_reconcile firewall_adopt vpn_prepare_wireguard vpn_prepare_openvpn vpn_prepare_import vpn_import_create vpn_import_cancel vpn_connect vpn_authenticate vpn_connect_saved vpn_disconnect vpn_remove vpn_restore vpn_wireguard_endpoint vpn_openvpn_endpoint vpn_dns vpn_address vpn_route vpn_routing vpn_wireguard_routes printers_default printers_pause printers_resume printers_cancel printers_test printers_remove printers_option printers_add printers_find printers_look printers_setup printers_discovery_on printers_discovery_off scanners_document scanners_page scanners_save scanners_discard scanners_photo scanners_remove timer_start timer_pause timer_stop timer_add timer_restore timer_again stopwatch_run stopwatch_lap stopwatch_clear time_format time_week time_zone time_auto time_date time_time wifi_power wifi_connect wifi_disconnect wifi_forget bluetooth_connect bluetooth_disconnect bluetooth_pair bluetooth_forget bluetooth_scan bluetooth_power output_restore output_use output_volume output_adjust output_mute output_unmute microphone_restore microphone_use microphone_volume microphone_adjust microphone_mute microphone_unmute media_play media_pause media_toggle media_next media_previous media_stop media_player theme_palette theme_copy_color theme_export_palette theme_save theme_delete theme_restore theme_rename theme_duplicate theme_export theme_publish theme_install theme_color theme_colors theme_pointer theme_clock theme_pair theme_portrait theme_panel theme_loop theme_reel theme_back theme_text theme_transparency theme_preview theme_animation theme_saver theme_family theme_face theme_motion theme_alpha theme_wallpaper theme_wallpaper_color theme_wallpaper_picture theme_picture theme_words window_split window_tabs window_stacked window_restore window_move window_place window_focus window_close window_end window_force window_capture notes_new notes_open notes_add notes_append notes_find reminders_add reminders_done reminders_snooze reminders_restore reminders_delete display_idle display_lock display_brightness display_scale display_mode display_position display_place display_transform display_restore display_keep display_back display_main display_on display_off display_vrr display_hdr display_mirror display_touch keyboard_use keyboard_osk keyboard_header keyboard_repeat_delay keyboard_repeat_rate keyboard_caps keyboard_compose keyboard_remove mouse_speed mouse_acceleration mouse_natural_scroll mouse_scroll_speed mouse_primary touchpad_speed touchpad_tap touchpad_natural_scroll touchpad_scroll_speed touchpad_right_click touchpad_typing_off touchpad_mouse_off notifications_do_not_disturb notifications_dismiss notifications_restore storage_mount storage_unmount storage_open storage_eject storage_unlock storage_lock storage_connect storage_disconnect storage_forget storage_login storage_restore power_lock power_suspend power_logout power_restart power_shutdown power_battery_warning power_battery_shutdown passwords_unlock passwords_lock passwords_add passwords_copy passwords_rename passwords_change passwords_remove accounts_ai accounts_own_password accounts_add accounts_role accounts_disable accounts_enable accounts_remove accounts_password accounts_group_add accounts_group_remove accounts_member_add accounts_member_remove accounts_downloads bar_on bar_off bar_top bar_bottom bar_left bar_right bar_size bar_show bar_tray bar_motion pad_place pad_show pad_header home_show home_size home_spacing home_semantic home_previews home_attach home_types home_model home_clipboard calc bar_workspaces bar_module bar_move bar_settings bar_restore layout_open layout_new layout_save layout_add layout_delete layout_restore layout_rename layout_back apps_open apps_terminal about_open about_site undo_all files_browse files_open files_install files_app files_show files_attach files_reveal files_rename files_move files_copy files_extract files_compress files_trash files_restore files_purge files_empty files_new_folder files_new_text files_sort files_find files_say files_play files_stop wired_address wired_auto wired_method wired_dns wired_restore wifi_address wifi_auto wifi_method wifi_dns wifi_restore wifi_setup wifi_hidden system_check system_fix system_copy_details system_update system_update_system system_export system_front system_end system_force system_measure system_memory_guard system_clean_packages"
# the scrubber for every string a provider hands on: what can redraw or
# reorder a screen goes
#   C0 but the tab, DEL and C1            \u0000-\u0008 \u000b-\u001f \u007f-\u009f
#   the bidi controls                     \u061c \u200e \u200f \u202a-\u202e \u2066-\u2069
#   the zero-width set                    \u00ad \u180e \u200b-\u200d \u2060-\u2065 \ufeff
#   the letters drawn as a blank          \u115f \u1160 \u3164 \uffa0
#   the annotation marks, the tag block   \ufff9-\ufffb U+E0000-U+E007F
#   the line and paragraph separators     \u2028 \u2029
SCRUB_UNSEEN='\u00ad\u061c\u115f\u1160\u180e\u200b-\u200f\u2028-\u202e\u2060-\u2069\u3164\ufeff\uffa0\ufff9-\ufffb\udb40\udc00-\udb40\udc7f'   # what jq drops past C0, DEL and C1; the tag block as its surrogates
SCRUB_JQ='gsub("[\u0000-\u0008\u000b-\u001f\u007f-\u009f'"$SCRUB_UNSEEN"']"; "")'
# the same on UTF-8 bytes, for an awk under LC_ALL=C; a tab goes too
SCRUB_AWK='function clean(s) { while (gsub(/[\001-\037\177]|\302[\200-\237\255]|\330\234|\341\205[\237\240]|\341\240\216|\342\200[\213-\217\250-\256]|\342\201[\240-\251]|\343\205\244|\357\273\277|\357\276\240|\357\277[\271-\273]|\363\240[\200\201][\200-\277]/, "", s)) ; return s }'
tool_args_json() {   # tool_args_json TOOL VALUE -> the call's arguments as JSON; a plain value without jq
    tool_spec "$1" || return 1
    if [ -z "$_tp" ]; then printf '{}'; return 0; fi
    case $_tk:$_te in level:|delta:|alpha:|minutes:|speed:|delay:)   # a plain number is written here, no jq
        case $2 in ''|*[!0-9.-]*|?*-*|*.*.*|-|.|*.|.*|-.*|0[0-9]*|-0[0-9]*) ;; *) printf '{"%s":%s}' "$_tp" "$2"; return 0 ;; esac ;;
    esac
    case $_tk:$_te:$2 in level:*|delta:*|alpha:*|minutes:*|speed:*|delay:*|*:?*:*) ;; *:*:*[!A-Za-z0-9._:+-]*) ;; *) printf '{"%s":"%s"}' "$_tp" "$2"; return 0 ;; esac
    tool_call_json "$1" "$2" | jq -c .arguments
}
scrub_text() {   # stdin -> the same lines scrubbed, a tab kept; where there is no jq, awk drops the same on each field
    if command -v jq >/dev/null 2>&1; then jq -Rr "$SCRUB_JQ" 2>/dev/null || :
    else LC_ALL=C tr -d '\000' | LC_ALL=C awk -F '\t' "$SCRUB_AWK"' BEGIN { OFS = "\t" } { for (i = 1; i <= NF; i++) $i = clean($i); print }'; fi   # awk reads no NUL
}

# tool_spec NAME -> _ts the section, _ta the panel's action (= takes the
# argument itself), _tp the argument, _tk its kind (string, level 0-100,
# bright, alpha 0-1, a|b a closed set), _tw what it says when asked for,
# _tq a secret argument, _te the extras (NAME:KIND, NAME? optional), _th
# the hints (r read only, d destructive, i idempotent, f free: names no
# row, o opens a window, w it first says whether it opens one, p a person's
# step: a terminal or root, from its row alone), _tt the title, _td the words for a person; false for no tool
tool_spec() {
    _tp=''; _tk=''; _tq=''; _tw=''; _te=''
    case ${1%%_*} in
        wired|wifi) tool_spec_network "$1" ;;
        vpn) tool_spec_vpn "$1" ;;
        firewall) tool_spec_firewall "$1" ;;
        printers) tool_spec_printers "$1" ;;
        scanners) tool_spec_scanners "$1" ;;
        bluetooth) tool_spec_bt "$1" ;;
        output|microphone) tool_spec_sound "$1" ;;
        media) tool_spec_media "$1" ;;
        theme) tool_spec_theme "$1" ;;
        window) tool_spec_window "$1" ;;
        notes) tool_spec_notes "$1" ;;
        reminders) tool_spec_reminders "$1" ;;
        display|clock|time|timer|stopwatch) tool_spec_display "$1" ;;   # the time tools, the timers and the stopwatch are the calendar's clock section's (#a5-timer)
        language) case $1 in
            language_use) _ts=language _ta=use _tp=language _tk="auto|en$(lang_codes | grep -vx en | sed 's/^/|/' | tr -d '\n')" _th=if _tt='language LANGUAGE' _td='The language of the screen: auto follows the system, or a language code. Windows opened after it speak it.' ;;
            *) return 1 ;; esac ;;
        keyboard|mouse|touchpad) tool_spec_input "$1" ;;
        notifications|storage|power|bar) tool_spec_system "$1" ;;
        pad) tool_spec_system "$1" ;;   # the pad's tools are the bar's section's (v0.193)
        home|calc) tool_spec_home "$1" ;;
        layout|apps|about|system|undo) tool_spec_desktop "$1" ;;
        files) tool_spec_files "$1" ;;
        passwords) tool_spec_vault "$1" ;;
        clipboard) tool_spec_clipboard "$1" ;;
        accounts) tool_spec_accounts "$1" ;;
        *) return 1 ;;
    esac
}
tool_spec_accounts() {   # the accounts tools: a person's steps alone (p); a change runs through the accounts helper (accounts.sh), with the administrator's password where it is asked
    case $1 in
        accounts_ai)           _ts=accounts _ta=ai _tp=level _tk='off|read|act' _th=ip _tt='accounts ai LEVEL' _td='How far the AI may act for your account: off, read only, or act after you approve.' ;;
        accounts_own_password) _ts=accounts _ta=own-password _th=op _tt='accounts own password' _td='Change your password in a terminal: passwd asks for the old one first.' ;;
        accounts_add)          _ts=accounts _ta=add _tp=name _tk=string _tw='the new account, lowercase' _te='new_password:secret' _tq=password _th=p _tt='accounts add NAME' _td='Add a standard user with a password.' ;;
        accounts_downloads)    _ts=accounts _ta=downloads _tp=name _tk=string _te='to:on|off' _tq=password _th=p _tt='accounts downloads NAME' _td='Whether an account may run downloaded programs and install downloaded packages from home, each time after a typed yes. Off on every install; an administrator sets it.' ;;
        accounts_role)         _ts=accounts _ta=role _tp=name _tk=string _te='role:admin|standard' _tq=password _th=p _tt='accounts role NAME' _td='Make an account an administrator, or a standard one. The last administrator stays one.' ;;
        accounts_disable)      _ts=accounts _ta=disable _tp=name _tk=string _tq=password _th=dp _tt='accounts disable NAME' _td='Stop an account logging in; its files stay.' ;;
        accounts_enable)       _ts=accounts _ta=enable _tp=name _tk=string _tq=password _th=p _tt='accounts enable NAME' _td='Let a disabled account log in again.' ;;
        accounts_remove)       _ts=accounts _ta=remove _tp=name _tk=string _te='home:keep|delete' _tq=password _th=dp _tt='accounts remove NAME' _td='Remove an account, keeping or deleting its home folder.' ;;
        accounts_password)     _ts=accounts _ta=password _tp=name _tk=string _te='new_password:secret' _tq=password _th=p _tt='accounts password NAME' _td='Set a new password for an account. Its saved passwords keyring opens with the old one only.' ;;
        accounts_group_add)    _ts=accounts _ta=group-add _tp=name _tk=string _tq=password _th=p _tt='accounts group add NAME' _td='Add a group.' ;;
        accounts_group_remove) _ts=accounts _ta=group-remove _tp=name _tk=string _tq=password _th=dp _tt='accounts group remove NAME' _td='Remove a group made here; its members stay.' ;;
        accounts_member_add)   _ts=accounts _ta=member-add _tp=name _tk=string _te='group:name' _tq=password _th=p _tt='accounts member add NAME' _td='Add an account to a group made here.' ;;
        accounts_member_remove) _ts=accounts _ta=member-remove _tp=name _tk=string _te='group:name' _tq=password _th=dp _tt='accounts member remove NAME' _td='Remove an account from a group made here.' ;;
        *) return 1 ;;
    esac
}
tool_spec_vault() {   # the passwords tools: every one a person's step, never a model's (p): the keyring's entries are no model's to see
    case $1 in
        passwords_unlock) _ts=passwords _ta=unlock _tq=password _th=p _tt='passwords unlock' _td='Unlock the keyring with the login password.' ;;
        passwords_lock)   _ts=passwords _ta=lock _th=ip _tt='passwords lock' _td='Lock the keyring: apps and the dialog ask for the password again.' ;;
        passwords_add)    _ts=passwords _ta=add _tp=name _tk=string _tw='what to call it: the site or the app' _tq=password _th=p _tt='passwords add NAME' _td='Save a password under a name; left blank, a strong one is made.' ;;
        passwords_copy)   _ts=passwords _ta=copy _tp=id _tk=string _th=p _tt='passwords copy ID' _td='Copy a saved password; the clipboard clears in 30 seconds.' ;;
        passwords_rename) _ts=passwords _ta=rename _tp=id _tk=string _te='name:name' _th=p _tt='passwords rename ID' _td='Rename a saved password.' ;;
        passwords_change) _ts=passwords _ta=change _tp=id _tk=string _tq=password _th=p _tt='passwords change ID' _td='Change a saved password; left blank, a strong one is made.' ;;
        passwords_remove) _ts=passwords _ta=remove _tp=id _tk=string _th=dp _tt='passwords remove ID' _td='Remove a saved password for good.' ;;
        *) return 1 ;;
    esac
}
tool_spec_network() {   # the wired and wifi tools
    case $1 in
        wired_address|wifi_address) _ts=${1%%_*} _ta=address _tp=device _tk=string _te='address:net gateway:net' _th=fda _tt="$_ts address DEVICE" _td='Set a manual address and gateway (or none) for the selected ipv4 or ipv6 connection. Use its exact current reference. The other ip family stays unchanged. The connection may drop.' ;;
        wired_auto|wifi_auto) _ts=${1%%_*} _ta=auto _tp=device _tk=string _th=fda _tt="$_ts auto DEVICE" _td='Use automatic addressing for the selected ipv4 or ipv6 connection, including DHCP and ipv6 router advertisements. Use its exact current reference. The connection may drop.' ;;
        wired_method|wifi_method) _ts=${1%%_*} _ta=method _tp=device _tk=string _te='method:off|link-local' _th=fda _tt="$_ts method DEVICE" _td='Turn the selected ipv4 or ipv6 connection off, or give it a link-local address only, with no lease and no router. Use its exact current reference. The connection may drop.' ;;
        wired_dns|wifi_dns) _ts=${1%%_*} _ta=dns _tp=device _tk=string _te='servers:net' _th=fda _tt="$_ts dns DEVICE" _td='Set dns servers for the selected ipv4 or ipv6 connection, or auto for automatic dns servers. Use its exact current reference. A wrong server stops sites from loading.' ;;
        wired_restore|wifi_restore) _ts=${1%%_*} _ta=restore _tp=receipt _tk=string _th=fda _tt="$_ts restore RECEIPT" _td='Undo an ip address change or a wi-fi join from its receipt, keeping other changes. The connection may drop.' ;;
        wifi_setup)        _ts=wifi _ta=setup _th=op _tt='wifi setup' _td='Set up wi-fi in a terminal window: install and start NetworkManager, where nothing holds the wi-fi interface. A person starts it.' ;;
        wifi_hidden)       _ts=wifi _ta=hidden _tp=device _tk=string _te='name:name security:open|wpa2|wpa3' _tq=password _th=fdpa _tt='wifi hidden DEVICE' _td='Join a hidden network on the exact observed Wi-Fi interface, with its case-sensitive name and explicit security. Protected networks need human secure input. Guarded recovery preserves the previous native profile.' ;;
        wifi_connect)      _ts=wifi _ta=connect _tp=name _tk=string _tq=password _th=a _tt='wifi connect ID' _td='Connect to an exact native access point or saved profile from the current Wi-Fi rows. New profiles require human secure input when protected.' ;;
        wifi_disconnect)   _ts=wifi _ta=disconnect _tp=name _tk=string _th=ia _tt='wifi disconnect ID' _td='Disconnect the exact connected native profile from the current Wi-Fi rows.' ;;
        wifi_forget)       _ts=wifi _ta=forget _tp=name _tk=string _th=dia _tt='wifi forget ID' _td='Forget the exact saved network from the current wi-fi rows and check it is gone.' ;;
        wifi_power)        _ts=wifi _ta=power _tp=state _tk='on|off' _th=ia _tt='wifi power STATE' _td='Turn wi-fi on or off. Off, no network can connect.' ;;
        *) return 1 ;;
    esac
}
tool_spec_firewall() {
    _ts=firewall _tp=target _tk=string _th=fda
    case $1 in
        firewall_enable) _ta=enable _tt='firewall enable TARGET' _td='Enable the selected managed firewall policy in a timed recovery trial. Existing native policies retain authority. Requires human authorization.' ;;
        firewall_disable) _ta=disable _tt='firewall disable TARGET' _td='Disable the selected managed firewall policy in a recovery trial. Existing native policies retain authority. Requires human authorization.' ;;
        firewall_defaults) _ta=defaults _tt='firewall defaults TARGET' _td='Set inbound and outbound defaults for the exact managed policy, preserving its rules. Requires human authorization and confirmation of a recovery trial.' ;;
        firewall_rule) _ta=rule _tt='firewall rule TARGET' _td='Append a new rule or replace an exact rule by direction, protocol, port and interface. Preserve other rules. Requires an authorized recovery trial.' ;;
        firewall_remove_rule) _ta=remove-rule _tt='firewall remove-rule TARGET' _td='Remove one exact rule from the selected managed firewall policy. Preserve other rules and native policies. Requires an authorized recovery trial.' ;;
        firewall_confirm) _ta=confirm _th=fpa _tt='firewall confirm TARGET' _td='Keep the exact live firewall trial after the person verifies connectivity. Expired or replaced trials are refused. Requires human authorization.' ;;
        firewall_cancel) _ta=cancel _th=fa _tt='firewall cancel TARGET' _td='Cancel the exact live firewall trial and verify return to its previous managed policy. Preserve other native policies. Requires human authorization.' ;;
        firewall_reconcile) _ta=reconcile _th=fpa _tt="firewall reconcile TARGET" _td="Acknowledge verified native absence after an interrupted operation, retaining its unresolved receipt. Never replay or activate policy. Human only." ;;
        firewall_adopt) _ta=adopt _th=fpa _tt="firewall adopt TARGET" _td="Adopt the freshly verified current policy as a new baseline after an interrupted operation. Retain the old receipt as unconfirmed; no historical undo, native write or activation. Human only." ;;
        firewall_read) _ta=read _tp='' _tk='' _th=p _tt='firewall read' _td='Read the firewall state for the person who pressed Enter on it. Polkit may ask for a password.' ;;
        firewall_undo) _ta=undo _tt='firewall undo TARGET' _td='Trial the previous policy of the exact confirmed firewall change. Preserve unrelated native policy and require a fresh human authorization.' ;;
        *) return 1 ;;
    esac
}
tool_spec_vpn() {
    _ts=vpn _tp=profile _tk=string _th=fa
    case $1 in
        vpn_prepare_wireguard) _ta=prepare-wireguard _tp=name _th=fpa _tt='vpn prepare-wireguard NAME' _td='Privately prepare a WireGuard profile from human-entered addresses and keys. Empty private key generates one with native WireGuard. Review precedes saving; no connection is made.' ;;
        vpn_prepare_openvpn) _ta=prepare-openvpn _tp=name _th=fpa _tt='vpn prepare-openvpn NAME' _td='Privately prepare OpenVPN with certificates, a password, or both. Server authentication stays required. Review precedes saving; passwords are entered only when connecting.' ;;
        vpn_prepare_import) _ta=prepare-import _tp=source _tk=path _th=fpa _tt='vpn prepare-import SOURCE' _td='Privately prepare a human-selected native VPN file for review. No profile is saved or activated. Source contents and credentials stay with the host.' ;;
        vpn_import_create) _ta=import-create _tp=prepared _th=fpa _tt='vpn import-create PREPARED' _td='Save the exact privately prepared VPN import after human review. The profile is account-scoped and remains disconnected.' ;;
        vpn_import_cancel) _ta=import-cancel _tp=prepared _th=fip _tt='vpn import-cancel PREPARED' _td='Cancel an unsubmitted private VPN import and remove its staged credential files.' ;;
        vpn_connect) _ta=connect _tt='vpn connect PROFILE' _td='Connect the exact observed native VPN profile. Native authentication and keys stay with the host. Requires human authorization.' ;;
        vpn_authenticate) _ta=authenticate _th=fpa _tt='vpn authenticate PROFILE' _td='Connect the selected OpenVPN profile using private human password entry. Credentials exist only for this activation and are never saved by this operation.' ;;
        vpn_connect_saved) _ta=connect-saved _th=fpa _tt='vpn connect-saved PROFILE' _td='Connect the exact disconnected OpenVPN profile using its existing agent-owned credentials in the unlocked native keyring. Human only. No credential is displayed, saved or copied.' ;;
        vpn_disconnect) _ta=disconnect _th=fia _tt='vpn disconnect PROFILE' _td='Disconnect the exact observed VPN activation, preserving the base network and later activations. Requires human authorization.' ;;
        vpn_remove) _ta=remove _th=fda _tt='vpn remove PROFILE' _td='Remove the exact inactive native VPN profile and verify deletion. Its credentials cannot be restored from a public receipt. Requires human authorization.' ;;
        vpn_restore) _ta=restore _tp=receipt _tt='vpn restore RECEIPT' _td='Recover an owned VPN change from its exact receipt, preserving later native edits and connections. Requires human authorization.' ;;
        vpn_wireguard_endpoint) _ta=wireguard-endpoint _tt='vpn wireguard-endpoint PROFILE' _td='Set an inactive WireGuard profile peer endpoint using its public key. Private and preshared keys remain with the native manager. Requires human authorization.' ;;
        vpn_openvpn_endpoint) _ta=openvpn-endpoint _tt='vpn openvpn-endpoint PROFILE' _td='Set an inactive OpenVPN profile server, port and transport, preserving native authentication and other settings. Requires human authorization.' ;;
        vpn_address) _ta=address _tt='vpn address PROFILE' _td='Set an inactive VPN profile IPv4 or IPv6 addressing and gateway. Preserve DNS, routes and credentials. Requires human authorization.' ;;
        vpn_route) _ta=route _tt='vpn route PROFILE' _td='Add or remove one exact inactive VPN route by destination, gateway and metric. Preserve other routes and credentials. Requires human authorization.' ;;
        vpn_routing) _ta=routing _tt='vpn routing PROFILE' _td='Set automatic and default routing policy for one inactive VPN IP family. Preserve static routes and explicit gateways. Requires human authorization.' ;;
        vpn_wireguard_routes) _ta=wireguard-routes _tt='vpn wireguard-routes PROFILE' _td='Set the allowed networks for one exact WireGuard peer public key. Preserve other peers and credentials. Requires human authorization.' ;;
        vpn_dns) _ta=dns _tt='vpn dns PROFILE' _td='Set an inactive native VPN profile IPv4 or IPv6 DNS servers, or automatic DNS. Preserve the other family. Requires human authorization.' ;;
        *) return 1 ;;
    esac
}
tool_spec_printers() {   # the printers tools
    case $1 in
        printers_default) _ts=printers _ta=default _tp=name _tk=string _th=i _tt='printers default NAME' _td='Choose a configured native printer as the default.' ;;
        printers_pause) _ts=printers _ta=pause _tp=name _tk=string _th=i _tt='printers pause NAME' _td='Pause the configured print queue; resume takes it back. Native administrative permission may be needed.' ;;
        printers_resume) _ts=printers _ta=resume _tp=name _tk=string _th=i _tt='printers resume NAME' _td='Enable the configured print queue. Pending jobs may print.' ;;
        printers_cancel) _ts=printers _ta=cancel _tp=job _tk=string _th=d _tt='printers cancel JOB' _td='Cancel one pending job owned by the current user. The job cannot be restored.' ;;
        printers_test) _ts=printers _ta=test _tp=name _tk=string _th=a _tt='printers test NAME' _td='Print the CUPS test page on one configured printer. Requires human authorization.' ;;
        printers_remove) _ts=printers _ta=remove _tp=name _tk=string _th=da _tt='printers remove NAME' _td='Remove one configured printer from CUPS. Its settings cannot be restored; adding it again takes its defaults. CUPS administrators only. Requires human authorization.' ;;
        printers_option) _ts=printers _ta=option _tp=name _tk=string _te='setting:paper|type|source|sides|color|quality value:choice' _th=fi _tt='printers option NAME' _td="Set one of this account's printing preferences for a configured printer to a value its page lists: paper size, paper type, paper source, two-sided, color or quality." ;;
        printers_add) _ts=printers _ta=add _tp=address _tk=string _tw='192.0.2.20 or a uri' _te='name?:name driver?:ppd' _th=fp _tt='printers add ADDRESS' _td='Add a printer CUPS found, by the URI its add page lists, or what answers at an address the person gives: a printer (driverless IPP Everywhere first, else an installed driver made for its model; never shared on the network; CUPS administrators only) and an eSCL scanner, kept in this account'"'"'s settings. Requires human authorization.' ;;
        printers_find) _ts=printers _ta=find _th=rf _tt='printers find' _td='The printers and scanners on the network and on USB, as the add page lists them. It only looks: with network discovery off it looks for nothing and answers from what is known, with "discovery": "off".' ;;
        printers_look) _ts=printers _ta=look _th=p _tt='printers look' _td='Look for printers and scanners on the network and on USB now: a person'"'"'s find on the add page, the one lookup made with network discovery off.' ;;
        printers_setup) _ts=printers _ta=setup _th=op _tt='printers setup' _td='Set up printing in a terminal window: install CUPS and the scanner tool and start CUPS, listening on this computer alone. A person starts it.' ;;
        printers_discovery_on) _ts=printers _ta=discovery-on _th=op _tt='printers discovery-on' _td='Turn on network discovery in a terminal window: avahi-daemon finds printers and scanners and does not announce this computer. A person starts it.' ;;
        printers_discovery_off) _ts=printers _ta=discovery-off _th=op _tt='printers discovery-off' _td='Turn off network discovery in a terminal window: avahi-daemon and its socket stop, also after a restart. A person starts it.' ;;
        *) return 1 ;;
    esac
}
# a scan reads the page on the glass, whatever it is: a person allows each one, as a pairing
tool_spec_scanners() {   # the scanners tools
    case $1 in
        scanners_document) _ts=scanners _ta=document _tp=scanner _tk=string _th=a _tt='scanners document SCANNER' _td='Scan a new document in gray to a PDF in documents/scans: every sheet in the feeder, else the page on the glass. Requires human authorization. scanner is a row'"'"'s own, exactly as written.' ;;
        scanners_page)     _ts=scanners _ta=page _tp=scanner _tk=string _th=a _tt='scanners page SCANNER' _td='Add the next pages to the document being scanned on the scanner: every sheet in the feeder, else the page on the glass. Requires human authorization.' ;;
        scanners_save)     _ts=scanners _ta=save _th='' _tt='scanners save' _td='Finish the document being scanned; its PDF stays as it is.' ;;
        scanners_discard)  _ts=scanners _ta=discard _th=a _tt='scanners discard' _td='Move the document being scanned to the trash. Requires human authorization.' ;;
        scanners_photo)    _ts=scanners _ta=photo _tp=scanner _tk=string _te='format?:jpeg|png' _th=a _tt='scanners photo SCANNER' _td='Scan the photo on the scanner in color to a JPEG, or a PNG, in pictures/scans. Requires human authorization. scanner is a row'"'"'s own, exactly as written.' ;;
        scanners_remove)   _ts=scanners _ta=remove _tp=scanner _tk=string _th=da _tt='scanners remove SCANNER' _td='Remove one scanner added by address; adding it again takes its address. A scanner found on the network has none. Requires human authorization. scanner is a row'"'"'s own, exactly as written.' ;;
        *) return 1 ;;
    esac
}
tool_spec_bt() {   # the bluetooth tools
    case $1 in
        bluetooth_connect)    _ts=bluetooth _ta=connect _tp=name _tk=string _th=ia _tt='bluetooth connect ID' _td='Connect the exact device and adapter from the current bluetooth rows.' ;;
        bluetooth_disconnect) _ts=bluetooth _ta=disconnect _tp=name _tk=string _th=ia _tt='bluetooth disconnect ID' _td='Disconnect the exact device and adapter from the current bluetooth rows. It stays paired.' ;;
        bluetooth_forget)     _ts=bluetooth _ta=forget _tp=name _tk=string _th=ida _tt='bluetooth forget ID' _td='Forget the selected device, its pairing and its trust. Pair it again to connect.' ;;
        bluetooth_pair)       _ts=bluetooth _ta=pair _tp=name _tk=string _th=p _tt='bluetooth pair ID' _td='Pair the selected device on its selected adapter and connect it.' ;;
        bluetooth_scan)       _ts=bluetooth _ta=scan _th='' _tt='bluetooth scan' _td='Look for new devices nearby for 8 seconds.' ;;
        bluetooth_power)      _ts=bluetooth _ta=power _tp=state _tk='on|off' _te='adapter:port' _th=ia _tt='bluetooth power STATE ADAPTER' _td='Turn the selected bluetooth adapter on or off.' ;;
        *) return 1 ;;
    esac
}
# free, each of them: the player decides what it takes, and the one of play and pause its rows show changes as it plays
tool_spec_media() {   # the media tools: what a player is asked
    case $1 in
        media_play)        _ts=media _ta=play _th=if _tt='media play' _td='Play what is paused in the player in use.' ;;
        media_pause)       _ts=media _ta=pause _th=if _tt='media pause' _td='Pause what plays: music, a video, a podcast.' ;;
        media_toggle)      _ts=media _ta=toggle _th=f _tt='media toggle' _td='Pause what plays, or play what is paused.' ;;
        media_next)        _ts=media _ta=next _th=f _tt='media next' _td='Skip to the next track.' ;;
        media_previous)    _ts=media _ta=previous _th=f _tt='media previous' _td='Go back to the previous track.' ;;
        media_stop)        _ts=media _ta=stop _th=if _tt='media stop' _td='Stop what plays.' ;;
        media_player)      _ts=media _ta=player _tp=player _tk=string _te='to:play|pause|next|previous|stop' _th=if _tt='media player NAME' _td='Play, pause, stop or skip one player by its name, as its row on the sound page does: to is play, pause, next (the next track), previous (the track before) or stop. The bar and the media keys stay with the newest player to start.' ;;
        *) return 1 ;;
    esac
}
tool_spec_sound() {   # the output and microphone tools
    case $1 in
        output_restore|microphone_restore) _ts=${1%%_*} _ta=restore _tp=receipt _tk=string _th=f _tt="$_ts restore RECEIPT" _td='Undo the one sound change this receipt holds, after checking the device and its state.' ;;
        output_use)        _ts=output _ta=use _tp=name _tk=string _th=i _tt='output use NAME' _td='Play sound on another output device.' ;;
        output_volume)     _ts=output _ta=volume _tp=volume _tk=level _th=if _tt='output volume N' _td='Set the volume, 0 to 100. The level read back may differ by one point from mixer rounding; the result says the level set.' ;;
        output_adjust)     _ts=output _ta=adjust _tp=delta _tk=delta _th=f _tt='output adjust DELTA' _td='Change the volume by DELTA points from its level now: negative lowers, positive raises, kept within 0 to 100.' ;;
        output_mute)       _ts=output _ta=mute _th=if _tt='output mute' _td='Mute the output.' ;;
        output_unmute)     _ts=output _ta=unmute _th=if _tt='output unmute' _td='Unmute the output.' ;;
        microphone_use)    _ts=microphone _ta=use _tp=name _tk=string _th=i _tt='microphone use NAME' _td='Record from another microphone.' ;;
        microphone_volume) _ts=microphone _ta=volume _tp=volume _tk=level _th=if _tt='microphone volume N' _td='Set the microphone volume, 0 to 100. The level read back may differ by one point from mixer rounding; the result says the level set.' ;;
        microphone_adjust) _ts=microphone _ta=adjust _tp=delta _tk=delta _th=f _tt='microphone adjust DELTA' _td='Change the microphone volume by DELTA points from its level now: negative lowers, positive raises, kept within 0 to 100.' ;;
        microphone_mute)   _ts=microphone _ta=mute _th=if _tt='microphone mute' _td='Mute the microphone.' ;;
        microphone_unmute) _ts=microphone _ta=unmute _th=if _tt='microphone unmute' _td='Unmute the microphone.' ;;
        *) return 1 ;;
    esac
}
tool_spec_theme() {   # the theme tools
    case $1 in
        theme_device)      _ts=theme _ta=device _tp=name _tk=string _te='expected:choice' _th=fp _tt='apply system appearance' _td='Apply the login screen'"'"'s look for everyone on this machine: none, approved colors or the theme worn now. Requires a local administrator.'  ;;
        theme_palette)     _ts=theme _ta='=' _tp=name _tk=${THEME_ENUM_NOW:-$(theme_enum)} _th=i _tt='theme NAME' _td='Use a palette everywhere, a saved theme, a look from the last ten, or none. A near name, heard or typed, is the nearest palette: groove box dark is gruvbox-dark.' ;;
        theme_copy_color)  _ts=theme _ta=copy-color _tp=name _tk=string _te='key:name' _th=f _tt='copy palette color' _td='Copy one hex color from a theme to the clipboard.' ;;
        theme_export_palette) _ts=theme _ta=export-palette _tp=name _tk=string _te="format:$TERM_PALETTE_FORMATS" _th=f _tt='export terminal palette' _td='Save a theme'"'"'s colors for the chosen terminal in the downloads folder.' ;;
        theme_save)        _ts=theme _ta=save _tp=name _tk=string _tw='a name for this theme' _th=f _tt='theme save NAME' _td='Keep the look in use under a name: the palette, the wallpaper, the font and its size, the icon set, the animation, the transparency. After the look is made, never before it.' ;;
        theme_delete)      _ts=theme _ta=delete _tp=name _tk=string _th=dif _tt='theme delete NAME' _td='Delete a theme of yours. Undo brings it back.' ;;
        theme_export)      _ts=theme _ta=export _tp=name _tk=string _th=f _tt='theme export NAME' _td='A theme as NAME.spark-theme in the downloads folder, to share: its look, colors and pictures (no metadata). Moving pictures of your own stay here.' ;;
        theme_publish)     _ts=theme _ta=publish _tp=name _tk=string _th=po _tt='theme publish NAME' _td='Offer a theme of yours to the Gallery: its theme file is written to the downloads folder and the Gallery'"'"'s upload page opens in the browser, where the person adds it. Publishing is public and a person'"'"'s act alone.' ;;
        theme_install)     _ts=theme _ta=install _tp=path _tk=path _th=p _tt='theme install FILE' _td='A theme file someone shared (NAME.spark-theme): read as data, checked and saved in your themes, the look as it was. A person'"'"'s act alone.' ;;
        theme_color)       _ts=theme _ta=color _tp=word _tk='background|text|accent|muted|black|red|green|yellow|blue|magenta|cyan|white|bright-black|bright-red|bright-green|bright-yellow|bright-blue|bright-magenta|bright-cyan|bright-white' _te='color:color' _th=f _tt='theme color WORD COLOR' _td='One of the 20 colors of the theme in use as #rrggbb: a bundled theme changes as a look of its own until it is saved.' ;;
        theme_colors)      _ts=theme _ta=colors _tp=name _tk=string _th=f _tt='theme colors NAME' _td='The theme in use in another theme'"'"'s colors, the rest as it is.' ;;
        theme_pointer)     _ts=theme _ta=pointer _tp=name _tk=string _th=f _tt='theme pointer NAME' _td='The pointer: default, or a cursor theme'"'"'s name and its size in pixels (Adwaita 32).' ;;
        theme_clock)       _ts=theme _ta=clock _tp=to _tk='on|off' _th=f _tt='theme clock ON' _td='The clock over the art on the idle screen and the lock.' ;;
        theme_pair)        _ts=theme _ta=pair _tp=name _tk=string _th=f _tt='theme pair NAME' _td='The theme in use'"'"'s other variant: a theme in the other light, or none.' ;;
        theme_portrait)    _ts=theme _ta=portrait _tp=path _tk=art _th=f _tt='theme portrait PICTURE' _td='The picture a portrait screen shows, or none for the art fitted.' ;;
        theme_panel)       _ts=theme _ta=panel _tp=n _tk='2|3' _te='path:art' _th=f _tt='theme panel N PICTURE' _td='The picture on the second or third landscape screen from the left, or none; the theme'"'"'s picture leads, and a portrait screen shows its portrait.' ;;
        theme_loop)        _ts=theme _ta=loop _tp=role _tk=string _te='path:art' _th=f _tt='theme loop ROLE LOOP' _td='An MP4 animated wallpaper for one of the theme'"'"'s own pictures (landscape-1, portrait), or none.' ;;
        theme_reel)        _ts=theme _ta=reel _tp=which _tk='open|close' _te='path:art' _th=f _tt='theme reel WHICH REEL' _td='The dialog'"'"'s own opening or closing for the theme, an animated WebP, or none; with both it plays its own.' ;;
        theme_restore)     _ts=theme _ta=restore _tp=name _tk=string _th=f _tt='theme restore NAME' _td='A deleted theme of yours, back.' ;;
        theme_rename)      _ts=theme _ta=rename _tp=name _tk=string _te='to:name' _th=f _tt='theme rename NAME NEW' _td='Give a theme of yours a new name: its folder, its own files and the config when it is in use.' ;;
        theme_duplicate)   _ts=theme _ta=duplicate _tp=name _tk=string _te='to:name' _th=f _tt='theme duplicate NAME NEW' _td='Any theme as a new one of yours, to change: its colors, its pictures and animated wallpapers, its settings.' ;;
        theme_back)        _ts=theme _ta=back _th=f _tt='theme back' _td='The look before this one.' ;;   # free: no row carries it, the gate asks the history
        theme_text)        _ts=theme _ta=text _tp=size _tk='bigger|smaller|theme|6|7|8|9|10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32|33|34|35|36|37|38|39|40' _th='' _tt='theme text SIZE' _td='The text one size bigger or smaller, or a size from 6 to 40, on every surface.' ;;
        theme_wallpaper)   _ts=theme _ta=wallpaper _tp=name _tk=string _th=i _tt='theme wallpaper NAME' _td='The wallpaper: one of the illustrations, a picture of the theme'"'"'s own by its name, or default (the background, the palette a shade darker).' ;;
        theme_wallpaper_color) _ts=theme _ta=wallpaper-color _tp=color _tk=color _th=if _tt='theme wallpaper color COLOR' _td='A plain color as the wallpaper: a name (teal, navy, olive, maroon...) or #rrggbb.' ;;
        theme_wallpaper_picture) _ts=theme _ta=wallpaper-picture _tp=path _tk=path _th=if _tt='theme wallpaper picture PATH' _td='A picture or an MP4 video of yours as the wallpaper.' ;;
        theme_picture)     _ts=theme _ta=picture _tp=path _tk=path _te="face?:$(look_pick_list face) family?:$(look_pick_list family) animation?:$(look_pick_list animation)" _th=f _tt='theme picture PATH' _td='A theme from a picture of yours: its colors as the palette, the picture as the wallpaper; the font, the icon set and the animation when the words ask for them (as theme words takes them), else the font and the icon set in use and the animation the colors suggest.' ;;
        theme_words)       _ts=theme _ta=words _tp=hue _tk='red|orange|yellow|green|teal|blue|violet|pink|grey' _te="accent:red|orange|yellow|green|teal|blue|violet|pink|grey|same warmth:warm|neutral|cool contrast:soft|normal|high light:dark|light face:$(look_pick_list face) family:$(look_pick_list family) animation:$(look_pick_list animation) drawing:$(look_pick_list drawing) name:text" _th=f _tt='theme words HUE' _td='One whole look for one request: the hue of the background, the hue of the accent (same when the words name one color), how warm, how much contrast, dark or light; then the parts that fit the words, each weighed, none by habit. face: neon for plain and modern, argon for soft and friendly, xenon for bookish and old, radon for handwritten and playful, krypton for technical and retro. family: star for night skies, space, magic and fine light looks; banner for bold, old, heraldic, sporty or retro looks; stone for calm, plain and solid ones. animation: moon for night, ripple for water and calm, tide for the sea, embers for fire, warmth and autumn, sun for day and summer, flight for wind, sky and spring. drawing: the scene closest to the words. And a short name from the words. A flag or a brand is one step with two hues, never two steps. A picture of yours as the wallpaper stays.' ;;
        theme_animation)   _ts=theme _ta=animation _tp=to _tk="next|back|none|theme|$(printf '%s' "$ANIMATION_NAMES" | tr ' ' '|')" _th='' _tt='theme animation NAME' _td='The dialog'"'"'s animation as it opens and closes: one by name, none for no motion, or the next or the one before.' ;;
        theme_saver)       _ts=theme _ta=saver _tp=name _tk="$(saver_enum)" _th='' _tt='theme saver NAME' _td='What the idle screen shows behind its clock: clock (the clock alone), art (the theme'"'"'s art on each screen), or an animation where python3 runs one: spark, starfield or drift.' ;;
        # the names before v0.193, unlisted, for one update: each answers as its new one does (bar labels, home icons, home spacing)
        theme_face)        _ts=theme _ta=face _tp=to _tk='neon|argon|xenon|radon|krypton|theme' _th='' _tt='theme face NAME' _td='The font, one of Monaspace'"'"'s five, at the size it has: neon (the default), argon, xenon, radon or krypton.' ;;
        theme_family)      _ts=theme _ta=family _tp=to _tk='stone|star|banner|theme' _th='' _tt='theme family NAME' _td='The icon set: the signs of the dialog, the bar'"'"'s gauges and workspaces, and the animations while it waits. stone (the default), star or banner.' ;;
        theme_online)      _ts=theme _ta=online _tp=to _tk='on|off' _th=fp _tt='theme online ON' _td='Whether Home reads the Gallery from github.com when exhibitions opens. The answer of the person.' ;;
        theme_keep)        _ts=theme _ta=keep _tp=name _tk=string _th=fp _tt='theme keep NAME' _td='An exhibition of the Gallery or one of its works, fetched, checked and kept; the look as it was. An act of the person.' ;;
        theme_let_go)      _ts=theme _ta='let go' _tp=name _tk=string _th=fp _tt='theme let go NAME' _td='A kept exhibition or one kept work off this computer; a work in use stays. An act of the person.' ;;
        theme_job)         _ts=theme _ta=job _tp=id _tk=string _th=rp _tt='theme job ID' _td='How far the keep of an exhibition is: a person looking at its row.' ;;
        theme_job_stop)    _ts=theme _ta=job-stop _tp=id _tk=string _th=p _tt='theme job stop ID' _td='Stop the keep of an exhibition; the works kept before it stay.' ;;
        theme_motion)      _ts=theme _ta=motion _tp=to _tk='on|off' _th='' _tt='theme motion ON' _td='The wallpaper moving (on), where the illustration has a motion, or still (off, the default).' ;;
        theme_transparency) _ts=theme _ta=transparency _tp=amount _tk='more|less|theme|0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32|33|34|35|36|37|38|39|40|41|42|43|44|45|46|47|48|49|50' _th='' _tt='theme transparency AMOUNT' _td='The windows more or less transparent, or a percent from 0 (off) to 50.' ;;
        theme_preview)     _ts=theme _ta=preview _tp=name _tk="${THEME_ENUM_NOW:-$(theme_enum)}|off" _th='' _tt='theme preview NAME' _td='A palette on the screen while it is looked at, nothing kept; off puts the one in use back.' ;;
        theme_alpha)       _ts=theme _ta=alpha _tp=value _tk=alpha _th=if _tt='theme alpha N' _td='How solid the windows are, 0 to 1.' ;;
        *) return 1 ;;
    esac
}
tool_spec_window() {   # the window tools
    case $1 in
        window_split)      _ts=window _ta=split _th=if _tt='window split' _td='Windows side by side, on this workspace now and on every new one.' ;;
        window_tabs)       _ts=window _ta=tabs _th=if _tt='window tabs' _td='Windows in tabs, on this workspace now and on every new one.' ;;
        window_stacked)    _ts=window _ta=stacked _th=if _tt='window stacked' _td='Windows stacked, on this workspace now and on every new one.' ;;
        window_restore)    _ts=window _ta=restore _tp=to _tk='split|tabs|stacked' _te='now:text' _th=if _tt='window restore TO' _td='The default and this workspace as they were: the undo of an arrangement.' ;;
        window_move)       _ts=window _ta=move _tp=name _tk=string _te='to:text' _th=if _tt='window move NAME' _td='Move one open window to a workspace, by its native container ID from the row. The to argument is the workspace number.' ;;
        window_place)      _ts=window _ta=place _tp=name _tk=string _te='how:text' _th=if _tt='window place NAME' _td='How one open window sits, by its native container ID from the row. The how argument is tiled, floating, full, left, right, up, down or min.' ;;
        window_focus)      _ts=window _ta=focus _tp=name _tk=string _th=io _tt='window focus NAME' _td='Put one open window in front. Use its native container ID from the row, not its display label.' ;;
        window_close)      _ts=window _ta=close _tp=name _tk=string _th=d _tt='window close NAME' _td='Close one open window by its native container ID from the row. It cannot be undone.' ;;
        window_end)        _ts=window _ta=end _tp=name _tk=string _th=d _tt='window end NAME' _td='End the program behind a window that did not close, with everything it started. Offered only after a close that left the window. Unsaved work is lost.' ;;
        window_force)      _ts=window _ta=force _tp=name _tk=string _th=d _tt='window force NAME' _td='Force what an end left running of the program behind a window. Offered only after an end that did not finish. Unsaved work is lost.' ;;
        window_capture)    _ts=window _ta=capture _tp=what _tk='screen|area|window' _te='name:text' _th=f _tt='window capture WHAT' _td='A picture of the screen, of an area you drag, or of a window, in ~/pictures/screenshots. The name argument is the window by its native container ID; with none, the window in front.' ;;
        *) return 1 ;;
    esac
}
tool_spec_notes() {   # the notes tools
    case $1 in
        notes_new)         _ts=notes _ta=new _te='folder?:path' _th=f _tt='notes new' _td='Open a blank note in the app the system assigns, for the person to write, named by the date and time. No supplied text is saved. folder is a folder in the notes folder; with none, the notes folder itself.' ;;
        notes_open)        _ts=notes _ta=open _tp=name _tk=string _th=fow _tt='notes open NAME' _td='Only open a note in the app the system assigns; this does not append or save supplied text. To append text, use notes_append. name is the note'"'"'s path in the notes folder, from a row or result.' ;;
        notes_add)         _ts=notes _ta=add _tp=text _tk=string _th=f _tt='notes add TEXT' _td='Create a new note in the notes folder: the first line of text is its file name (.md added), the text its content. The result gives the file name. To append to an existing note, use notes_append with its path. NAME: TEXT appends TEXT to the note NAME when there is one, and makes it when not.' ;;
        notes_append)      _ts=notes _ta=append _tp=name _tk=string _th=f _tt='notes append NAME' _td='Append text verbatim as a bullet, preserving spaces and line breaks. name is the note'"'"'s path in the notes folder, from a row or result, never a guessed title.' ;;
        notes_find)        _ts=notes _ta=find _tp=words _tk=string _th=rf _tt='notes find WORDS' _td='Which notes hold these words in their name or their text, in any order, and the line that does.' ;;
        *) return 1 ;;
    esac
}
tool_spec_reminders() {   # the reminders tools
    case $1 in
        reminders_add)     _ts=reminders _ta=add _tp=words _tk=string _tw='when and what: fri 9am call the vet' _th=f _tt='reminders add WORDS' _td='Save a reminder at a local time to come. words: a day and a time then the title (tomorrow 09:00 call the dentist), a time alone for today or else tomorrow (5pm gym), or in N minutes or hours before or after the title. Keep the words as the person said them; never invent a time. With no time in the words the provider asks for one.' ;;
        reminders_done)    _ts=reminders _ta='done' _tp=name _tk=string _th='' _tt='reminders done NAME' _td='Put aside one due or future reminder by its UID from the row. Undo brings that exact event back for 30 days.' ;;
        reminders_delete)  _ts=reminders _ta=delete _tp=name _tk=string _th='' _tt='reminders delete NAME' _td='Delete one reminder by its UID from the row: the event goes. Undo brings it back while this window is open.' ;;
        reminders_restore) _ts=reminders _ta=restore _tp=name _tk=string _th=f _tt='reminders restore NAME' _td='Bring back a reminder marked done in the last 30 days.' ;;
        reminders_snooze)  _ts=reminders _ta=snooze _tp=name _tk=string _th='' _tt='reminders snooze NAME' _td='Move one reminder, identified by its UID from the row, to 10 minutes from now.' ;;
        *) return 1 ;;
    esac
}
tool_spec_display() {   # the display and clock tools
    case $1 in
        display_idle)      _ts=display _ta=idle _tp=minutes _tk=minutes _th=if _tt='display idle N' _td='Show the idle screen after N idle minutes; 0 never.' ;;
        display_lock)      _ts=display _ta=lock _tp=minutes _tk=minutes _th=if _tt='display lock N' _td='Lock the screen after N idle minutes; 0 never.' ;;
        display_saver)     _ts=display _ta=saver _tp=name _tk="$(saver_enum)" _th=f _tt='display saver NAME' _td='Before v0.193: theme_saver.' ;;   # unlisted, for one update
        display_brightness) _ts=display _ta=brightness _tp=level _tk=bright _te='screen?:port' _th=if _tt='display brightness N' _td='Set a screen'"'"'s brightness, 1 to 100, or up or down a step: the screen by its port, else the focused one.' ;;
        display_scale) _ts=display _ta=scale _tp=screen _tk=string _te='scale:scale' _th=if _tt='screen scale' _td='Set the scale on one connected screen; larger means larger text.' ;;
        display_mode) _ts=display _ta=mode _tp=screen _tk=string _te='mode:mode' _th=if _tt='screen mode' _td='Set one of the resolutions offered by the connected screen.' ;;
        display_restore) _ts=display _ta=restore _tp=receipt _tk=string _th=f _tt="display restore RECEIPT" _td="Restore a verified display change only while the connected screens and saved settings still match its result." ;;
        display_position) _ts=display _ta=position _tp=screen _tk=string _te='x:coordinate y:coordinate' _th=if _tt='screen position' _td='Place a connected screen at absolute layout coordinates.' ;;
        display_place) _ts=display _ta=place _tp=screen _tk=string _te='side:left-of|right-of|above|below other:port' _th=if _tt='screen arrangement' _td='Place a connected screen beside another active screen.' ;;
        display_transform) _ts=display _ta=transform _tp=screen _tk=string _te='transform:normal|90|180|270' _th=if _tt='screen orientation' _td='Turn a connected screen: normal, or 90, 180 or 270 degrees clockwise. No mirrored orientation.' ;;
        display_keep) _ts=display _ta=keep _tp=screen _tk=string _te=trial:token _th=ifp _tt='screen keep' _td='Keep the resolution, scale or turn being tried on a screen, before it goes back by itself. The person who sees the screen says it.' ;;
        display_back) _ts=display _ta=back _tp=screen _tk=string _te=trial:token _th=ifp _tt='screen back' _td='Put a screen back as it was before the resolution, scale or turn being tried on it.' ;;
        display_vrr) _ts=display _ta=vrr _tp=screen _tk=string _te='state:on|off' _th=if _tt='screen variable refresh rate' _td='Turn variable refresh rate (adaptive sync) on or off on a connected screen that has it.' ;;
        display_hdr) _ts=display _ta=hdr _tp=screen _tk=string _te='state:on|off' _th=if _tt='screen HDR' _td='Turn HDR on or off on a connected screen that has it.' ;;
        display_mirror) _ts=display _ta=mirror _tp=screen _tk=string _te='source:port' _th=if _tt='screen mirror' _td='Show another active screen'"'"'s picture on this one, now and at the next login; source none shows its own again.' ;;
        display_touch) _ts=display _ta=touch _tp=device _tk=string _te='screen:port' _th=if _tt='touch screen' _td='Put a touchscreen or pen, by its id from the display rows, on an active screen by its port, now and at the next login; auto is the compositor'"'"'s own choice.' ;;
        display_main) _ts=display _ta=main _tp=screen _tk=string _th=if _tt='screen main' _td='Make a connected screen the main one: workspace 1, the focus at the start and the login screen go to it.' ;;
        display_on) _ts=display _ta=screen-on _tp=screen _tk=string _th=if _tt='screen on' _td='Enable a connected screen now and at the next login.' ;;
        display_off) _ts=display _ta=screen-off _tp=screen _tk=string _th=if _tt='screen off' _td='Disable a connected screen now and at the next login; the last active screen stays on.' ;;
        timer_start)       _ts=clock _ta=timer-start _tp=length _tk=string _th=f _tt='timer start LENGTH' _td='Start a timer: length is like 10m, 1h30m or 90s (24 hours at most), then its words; five at once at most. It rings at its end where our bar runs.' ;;
        timer_pause)       _ts=clock _ta=timer-pause _tp=name _tk=string _th='' _tt='timer pause NAME' _td='Pause a running timer, or let a paused one go on. name is its id from the row.' ;;
        timer_stop)        _ts=clock _ta=timer-stop _tp=name _tk=string _th='' _tt='timer stop NAME' _td='Stop a timer; an ended one is done. Undo brings a stopped one back while its end has not passed.' ;;
        timer_add)         _ts=clock _ta=timer-add _tp=name _tk=string _te='minutes:1|5' _th='' _tt='timer add NAME' _td='One minute or five more on a timer.' ;;
        timer_restore)     _ts=clock _ta=timer-restore _tp=name _tk=string _th=pf _tt='timer restore NAME' _td='A stopped timer back, while its end has not passed.' ;;
        timer_again)       _ts=clock _ta=timer-again _tp=name _tk=string _th=p _tt='timer again NAME' _td='An ended timer started again, the same length.' ;;
        stopwatch_run)     _ts=clock _ta=stopwatch-run _th=p _tt='stopwatch run' _td='Start the stopwatch from where it stands, or stop it.' ;;
        stopwatch_lap)     _ts=clock _ta=stopwatch-lap _th=p _tt='stopwatch lap' _td='Mark a lap at the time run; 99 at most.' ;;
        stopwatch_clear)   _ts=clock _ta=stopwatch-clear _th=p _tt='stopwatch clear' _td='Clear the stopwatch and its laps.' ;;
        time_format) _ts=clock _ta=format _tp=format _tk='12|24' _th=if _tt='time format' _td='Show a 12 or 24 hour clock on the bar, Calendar and idle screen.' ;;
        time_week) _ts=clock _ta=week _tp=day _tk='sunday|monday' _th=if _tt='first day of week' _td='Start the Calendar week on Sunday or Monday.' ;;
        time_zone) _ts=clock _ta=zone _tp=zone _tk=string _th=ifd _tt='time zone' _td='Change the machine time zone through its native settings; undo puts the one before back. Requires system permission.' ;;
        time_auto) _ts=clock _ta=auto _tp=state _tk='on|off' _th=ifd _tt='automatic time' _td='Let the machine set its own time from the network (on, it syncs again), or set it by hand (off). Requires system permission.' ;;
        time_date) _ts=clock _ta=date _tp=date _tk=string _tw='YYYY-MM-DD' _th=fd _tt='date' _td='Set the machine date by hand while automatic time is off; undo sets it automatically again. Requires system permission.' ;;
        time_time) _ts=clock _ta=time _tp=time _tk=string _tw='HH:MM, or h:MM am or pm' _th=fd _tt='time' _td='Set the machine time by hand while automatic time is off; undo sets it automatically again. Requires system permission.' ;;
        *) return 1 ;;
    esac
}
tool_spec_input() {   # the keyboard and pointer tools
    case $1 in
        keyboard_header)   _ts=keyboard _ta=header _tp=state _tk='on|off' _th=i _tt='keyboard header STATE' _td='Show or hide the header for dragging the floating keyboard.' ;;
        keyboard_osk)      _ts=keyboard _ta=osk _tp=state _tk='on|off' _th=i _tt='keyboard osk STATE' _td='Show or hide the on-screen keyboard, which types into the focused app.' ;;
        keyboard_use)      _ts=keyboard _ta=use _tp=layout _tk=string _th=i _tt='keyboard use LAYOUT' _td='Type in a keyboard layout by its xkb name (br, de, us+intl); one not among yours is added first.' ;;
        mouse_speed)       _ts=mouse _ta=speed _tp=value _tk=speed _th=if _tt='mouse speed N' _td='Set the mouse speed, -1 to 1; 0 is the default.' ;;
        mouse_acceleration) _ts=mouse _ta=acceleration _tp=profile _tk='adaptive|flat' _th=if _tt='mouse acceleration PROFILE' _td='Speed the mouse up with a quick move (adaptive), or keep one speed (flat).' ;;
        mouse_natural_scroll) _ts=mouse _ta=natural-scroll _tp=state _tk='on|off' _th=if _tt='mouse natural-scroll STATE' _td='Natural scrolling for the mouse: the content follows the wheel.' ;;
        mouse_scroll_speed) _ts=mouse _ta=scroll-speed _tp=value _tk='0.5|1|1.5|2|3' _th=if _tt='mouse scroll-speed N' _td='How far one notch of the wheel scrolls: 1 is the default.' ;;
        mouse_primary)     _ts=mouse _ta=primary _tp=button _tk='left|right' _th=if _tt='mouse primary BUTTON' _td='The primary button: right swaps the buttons, for the left hand.' ;;
        touchpad_speed)    _ts=touchpad _ta=speed _tp=value _tk=speed _th=if _tt='touchpad speed N' _td='Set the touchpad speed, -1 to 1; 0 is the default.' ;;
        touchpad_tap)      _ts=touchpad _ta=tap _tp=state _tk='on|off' _th=if _tt='touchpad tap STATE' _td='Tap the touchpad to click.' ;;
        touchpad_natural_scroll) _ts=touchpad _ta=natural-scroll _tp=state _tk='on|off' _th=if _tt='touchpad natural-scroll STATE' _td='Natural scrolling for the touchpad: the content follows the fingers.' ;;
        touchpad_scroll_speed) _ts=touchpad _ta=scroll-speed _tp=value _tk='0.5|1|1.5|2|3' _th=if _tt='touchpad scroll-speed N' _td='How far two fingers scroll: 1 is the default.' ;;
        touchpad_right_click) _ts=touchpad _ta=right-click _tp=method _tk='standard|fingers|corners' _th=if _tt='touchpad right-click METHOD' _td='A right click as the touchpad gives it (standard), by two fingers on the pad, or by its bottom right corner.' ;;
        touchpad_typing_off) _ts=touchpad _ta=typing-off _tp=state _tk='on|off' _th=if _tt='touchpad typing-off STATE' _td='Pause the touchpad while you type (on).' ;;
        touchpad_mouse_off) _ts=touchpad _ta=mouse-off _tp=state _tk='on|off' _th=if _tt='touchpad mouse-off STATE' _td='Pause the touchpad while a mouse is plugged in (on).' ;;
        keyboard_repeat_delay) _ts=keyboard _ta=repeat-delay _tp=value _tk=delay _th=if _tt='keyboard repeat-delay N' _td='Milliseconds before a held key repeats, 100 to 2000.' ;;
        keyboard_repeat_rate) _ts=keyboard _ta=repeat-rate _tp=value _tk=level _th=if _tt='keyboard repeat-rate N' _td='Key repeats per second, 0 to 100; 0 disables repeat.' ;;
        keyboard_compose)  _ts=keyboard _ta=compose _tp=key _tk='none|ralt|menu|rwin' _th=if _tt='keyboard compose KEY' _td='A key that composes accents on any layout (right Alt, Menu or right Super), or none.' ;;
        keyboard_remove)   _ts=keyboard _ta=remove _tp=layout _tk=string _th=d _tt='keyboard remove LAYOUT' _td='Remove a keyboard layout; the last one stays.' ;;
        keyboard_caps)     _ts=keyboard _ta=caps _tp=key _tk='caps|control|escape' _th=if _tt='keyboard caps KEY' _td='Use Caps Lock as itself, Control or Escape.' ;;
        *) return 1 ;;
    esac
}
tool_spec_system() {   # the notifications, storage, power and bar tools
    case $1 in
        notifications_do_not_disturb) _ts=notifications _ta=do-not-disturb _tp=state _tk='on|off' _th=if _tt='notifications do-not-disturb STATE' _td='Keep notifications out of sight, or show them again; a critical one always shows.' ;;
        notifications_dismiss) _ts=notifications _ta=dismiss _th=i _tt='notifications dismiss' _td='Dismiss the notifications on the screen.' ;;
        notifications_restore) _ts=notifications _ta=restore _tp=id _tk=string _th='' _tt='notifications restore ID' _td='Show a notification of the history on the screen again, by its id on the notifications page.' ;;
        storage_mount)     _ts=storage _ta=mount _tp=name _tk=string _th=ia _tt='storage mount ID' _td='Mount the exact native volume identity from the current storage rows. Labels and device paths are not identities.' ;;
        storage_unmount)   _ts=storage _ta=unmount _tp=name _tk=string _th=ia _tt='storage unmount ID' _td='Unmount the exact native volume identity from the current storage rows.' ;;
        storage_open)      _ts=storage _ta=open _tp=name _tk=string _th=foa _tt='storage open ID' _td='Open a drive in the file manager, mounted first when it is not; a network drive by its address, connected first.' ;;
        storage_unlock)    _ts=storage _ta=unlock _tp=name _tk=string _tq=password _th=p _tt='storage unlock ID' _td='Unlock an encrypted volume on a removable drive with its passphrase, then mount it. A person types the passphrase.' ;;
        storage_lock)      _ts=storage _ta=lock _tp=name _tk=string _th=a _tt='storage lock ID' _td='Unmount an unlocked encrypted volume and lock it.' ;;
        storage_eject)     _ts=storage _ta=eject _tp=name _tk=string _th=a _tt='storage eject ID' _td='Unmount every part of a drive and power it off, so it can be taken out.' ;;
        storage_connect)   _ts=storage _ta=connect _tp=address _tk=string _tw='smb://server/share or nfs://server/path' _te='user?:user login?:on|off' _tq=password _th=fa _tt='storage connect ADDRESS' _td='Connect a network drive, an SMB share or an NFS export, by its address and the user it needs, and save it. A password comes only from the person and goes to the keyring; a saved share connects again from the keyring.' ;;
        storage_disconnect) _ts=storage _ta=disconnect _tp=address _tk=string _th=ia _tt='storage disconnect ADDRESS' _td='Disconnect a network drive by its address from the storage rows. It stays saved.' ;;
        storage_forget)    _ts=storage _ta=forget _tp=address _tk=string _th=da _tt='storage forget ADDRESS' _td='Disconnect a saved network drive and forget it. Its password stays in the keyring.' ;;
        storage_login)     _ts=storage _ta=login _tp=address _tk=string _te='state:on|off' _th=ia _tt='storage login ADDRESS' _td='Connect a saved network drive at each login, or stop.' ;;
        storage_restore)   _ts=storage _ta=restore _tp=address _tk=string _te='saved:login|yes|no connected:yes|no record?:forget' _th=fda _tt='storage restore ADDRESS' _td='Put a network drive back as it was before a step, the undo of connect, disconnect, forget and login: saved to connect at login, saved, or not saved; connected or not. The address carries the saved user.' ;;
        power_lock)        _ts=power _ta=lock _th=o _tt='power lock' _td='Lock the screen.' ;;
        power_suspend)     _ts=power _ta=suspend _th='' _tt='power suspend' _td='Lock the screen and suspend the computer. The answer comes when it wakes.' ;;
        power_logout)      _ts=power _ta=logout _th=d _tt='power logout' _td='Log out. Every window closes and the session ends.' ;;
        power_restart)     _ts=power _ta=restart _th=d _tt='power restart' _td='Restart the computer. Everything open closes and it starts again.' ;;
        power_shutdown)    _ts=power _ta=shutdown _th=d _tt='power shutdown' _td='Shut down the computer. Everything open closes and it turns off.' ;;
        power_battery_warning) _ts=power _ta=battery-warning _tp=state _tk='on|off' _th=if _tt='power battery-warning STATE' _td='The low battery warning on or off: a notification at 15 percent and one at 5.' ;;
        power_battery_shutdown) _ts=power _ta=battery-shutdown _tp=state _tk='on|off' _th=if _tt='power battery-shutdown STATE' _td='Shut down at low battery, on or off: near empty, a minute to cancel, then a clean shut down.' ;;
        bar_on)            _ts=bar _ta=on _th=if _tt='bar on' _td='Show the bar where it was: top, bottom, left or right.' ;;
        bar_off)           _ts=bar _ta=off _th=i _tt='bar off' _td='Hide the bar.' ;;
        bar_top)           _ts=bar _ta=top _th=i _tt='bar top' _td='Show the bar at the top of the screen.' ;;
        bar_left)           _ts=bar _ta=left _th=i _tt='bar left' _td='Show the bar on the left of the screen.' ;;
        bar_right)          _ts=bar _ta=right _th=i _tt='bar right' _td='Show the bar on the right of the screen.' ;;
        bar_bottom)        _ts=bar _ta=bottom _th=i _tt='bar bottom' _td='Show the bar at the bottom of the screen.' ;;
        bar_size)          _ts=bar _ta=size _tp=size _tk='auto|bigger|smaller|6|7|8|9|10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32|33|34|35|36|37|38|39|40' _th='' _tt='bar size SIZE' _td='The bar one size bigger or smaller, a text size from 6 to 40, or auto: the text size, larger on a tall screen.' ;;
        bar_show)          _ts=bar _ta=view _tp=to _tk='icons|names|theme' _th='' _tt='bar show TO' _td='Show the bar'"'"'s modules as icons (the default) or names; theme follows the theme.' ;;   # view: a row's show is the dialog's own action
        bar_motion)        _ts=bar _ta=motion _tp=state _tk='on|off' _th='' _tt='bar motion STATE' _td='Numbers on the bar roll to a new value and long text scrolls (on, the default), or both change at once (off).' ;;
        pad_place)         _ts=bar _ta=pad-place _tp=place _tk=string _te='width:text side:text height:text' _th='' _tt='pad place PLACE' _td='Where minimized windows stand and their size: bar, or top, bottom, left or right and center, start, end or pixels along that edge, or free X Y; the width (0: as wide as the screen allows), the width at a side (36 or more) and the height (0: as many rows as needed), in pixels.' ;;
        pad_show)          _ts=bar _ta=pad-show _tp=to _tk='icons|names|theme' _th='' _tt='pad show TO' _td='Show minimized windows as their apps'"'"' icons, the title under the pointer (the default), or as names, a slot a window; theme follows the theme.' ;;
        pad_header)        _ts=bar _ta=pad-header _tp=state _tk='on|off' _th='' _tt='pad header STATE' _td='A header across the top of minimized windows that says how many wait (on), or the grip alone (off, the default).' ;;
        bar_module)        _ts=bar _ta=module _tp=name _tk=$BAR_ENUM_MODULES _te='to:hidden|shown|number|gauge' _th=if _tt='bar module NAME' _td='How much of a module the bar shows: hidden, shown (its icon or name), number (its level beside it) or gauge (the number and a gauge). number and gauge are for levels only.' ;;
        bar_move)          _ts=bar _ta=move _tp=name _tk=$BAR_ENUM_MOVES _te="to?:first|last|left|right|before|after other?:$BAR_ENUM_MOVES" _th=f _tt='bar move NAME' _td='Move a module inside its group, or a group among the groups: first, last, one step left or right, before or after another. The name default resets the order.' ;;
        bar_settings)      _ts=bar _ta=settings _tp=name _tk=$BAR_ENUM_SETTINGS _th=ri _tt='bar settings NAME' _td='Open home at a module'"'"'s own settings page.' ;;
        bar_restore)       _ts=bar _ta=restore _tp=arrangement _tk=string _th=f _tt='bar restore ARRANGEMENT' _td='Put the bar'"'"'s order, hidden modules, numbers and gauges back as they were.' ;;
        bar_workspaces)    _ts=bar _ta=workspaces _tp=count _tk='1|2|3|4|5|6|7|8|9|10' _th=i _tt='bar workspaces COUNT' _td='How many workspaces always have a place on the bar, empty or not: 1 to 10. One past them shows while it is in use.' ;;
        bar_tray)          _ts=bar _ta=tray _tp=state _tk='on|off' _th=i _tt='bar tray STATE' _td='Show the icons apps put in the tray at the end of the bar, or keep them off it; the apps run either way.' ;;
        *) return 1 ;;
    esac
}
tool_spec_home() {   # home's tools (v0.193): its apps, its search and what the composer offers
    case $1 in
        home_size)         _ts=home _ta=size _tp=size _tk='auto|bigger|smaller|6|7|8|9|10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32|33|34|35|36|37|38|39|40' _th='' _tt='home size SIZE' _td='Home one size bigger or smaller, a text size from 6 to 40, or auto: the text size.' ;;
        home_show)         _ts=home _ta=view _tp=to _tk='icons|names|theme' _th='' _tt='home show TO' _td='Home shows each app by its icon and name (the default) or by its name alone; theme follows the theme again.' ;;
        home_spacing)      _ts=home _ta=spacing _tp=to _tk='none|groups|rows|theme' _th='' _tt='home spacing SET' _td='The space around the apps in home where they show icons: none, around the categories (groups, the default), or between the apps too (rows).' ;;
        home_semantic)     _ts=home _ta=semantic _tp=state _tk='on|off' _th='' _tt='home semantic STATE' _td='Search by meaning: with spark, home ranks its rows by what you mean (on, the default), or by the words alone (off).' ;;
        home_previews)     _ts=home _ta=previews _tp=state _tk='on|off' _th='' _tt='home previews STATE' _td='Show previews: what a file or a row shows, by itself in the actions panel and in full screen (on), or only when Space asks (off, the default).' ;;
        home_attach)       _ts=home _ta=attach _tp=state _tk='on|off' _th='' _tt='home attach STATE' _td='The plus that attaches a file to what you ask (on, the default), or none.' ;;
        calc)              _ts=home _ta=calc _tp=sum _tk=string _tw='a sum: 12*7, 15% of 80' _th=rf _tt='home calc SUM' _td='Work out a sum exactly, with no model: digits, + - * / ^, parentheses, percent and sqrt; 30 digits at most, past them a reason.' ;;
        home_types)        _ts=home _ta=types _tp=types _tk=string _th='' _tt='home types TYPES' _td='The file types the plus attaches, lower case with a space between: txt md.' ;;
        home_clipboard)    _ts=home _ta=clipboard _tp=state _tk='on|off' _th=p _tt='home clipboard STATE' _td='The clipboard history: the last 50 texts you copy, kept as plain text in your home for Super+Shift+V until removed, a password copied from a browser or a token from a terminal too; never a password manager'"'"'s copy (on). Or none kept and the history deleted (off, the default). A person turns it on.' ;;
        home_model)        _ts=home _ta=model _tp=state _tk='on|off' _th='' _tt='home model STATE' _td='The model chip, which shows the model spark uses and picks another (on, the default), or none.' ;;
        *) return 1 ;;
    esac
}
tool_spec_desktop() {   # the layout, apps, about, system and undo tools
    case $1 in
        layout_open)       _ts=layout _ta=open _tp=name _tk=string _th='' _tt='layout open NAME' _td='Open a saved layout.' ;;
        layout_new)        _ts=layout _ta=new _tp=words _tk=string _th=f _tt='layout new WORDS' _td='Open the apps for a task, picked by spark.' ;;
        layout_save)       _ts=layout _ta=save _tp=name _tk=string _th=f _tt='layout save NAME' _td='Save what is open on this workspace as a layout.' ;;
        layout_add)        _ts=layout _ta=add _tp=name _tk=string _th='' _tt='layout add NAME' _td='Open an app spark also suggested for the last layout.' ;;
        layout_delete)     _ts=layout _ta=delete _tp=name _tk=string _th=if _tt='layout delete NAME' _td='Delete a saved layout. Undo brings it back.' ;;
        layout_restore)    _ts=layout _ta=restore _tp=name _tk=string _th=f _tt='layout restore NAME' _td='A deleted layout, back.' ;;
        layout_rename)     _ts=layout _ta=rename _tp=name _tk=string _te='to:name' _th=f _tt='layout rename NAME' _td='Give a saved layout a new name.' ;;
        layout_back)       _ts=layout _ta=back _th=f _tt='layout back' _td='The layout before this one, opened again.' ;;
        apps_open)         _ts=apps _ta=open _tp=name _tk=string _th=o _tt='apps open NAME' _td='Open an app on this workspace.' ;;
        apps_terminal)     _ts=apps _ta=terminal _th=o _tt='apps terminal' _td='Open a terminal window.' ;;
        about_open)        _ts=about _ta=open _th=ri _tt='about open' _td='The version, the license and the credits.' ;;
        about_site)        _ts=about _ta=site _th=o _tt='about site' _td='Open the project page in the browser.' ;;
        system_check)       _ts=system _ta=check _th=rf _tt='system check' _td='Run spark-shell check again and keep its result.' ;;
        system_fix)         _ts=system _ta=fix _tp=command _tk=string _th=ofp _tt='system fix COMMAND' _td='Run a fix the last check gave, a spark-shell command, in a terminal window.' ;;
        system_copy_details) _ts=system _ta=copy-details _th=f _tt='system copy details' _td='Copy the hardware and software details to the clipboard, for a bug report.' ;;
        system_update)      _ts=system _ta=update _th=ofp _tt='system update' _td='Run spark-shell update in a terminal window.' ;;
        system_update_system) _ts=system _ta=update-system _th=ofp _tt='system update system' _td='Run the system upgrade in a terminal window.' ;;
        system_export)      _ts=system _ta=export _th=f _tt='system export' _td='Save the installed software as a CycloneDX file.' ;;
        system_front)       _ts=system _ta=front _tp=name _tk=string _th=of _tt='system front NAME' _td='Put a running program'"'"'s newest window in front.' ;;
        system_measure)     _ts=system _ta=measure _th=rf _tt='system measure' _td='Measure what uses the disk again: your home by folder, the trash, the package cache and the app caches.' ;;
        system_memory_guard) _ts=system _ta=memory-guard _tp=state _tk='on|off' _th=p _tt='system memory-guard STATE' _td='The memory guard: when available memory falls under its floor it stops one of your programs, never the desktop, and says which (on, the default), or it does nothing (off). A person turns it on or off.' ;;
        system_clean_packages) _ts=system _ta=clean-packages _th=ofp _tt='system clean packages' _td='Run the package manager'"'"'s clean of its download cache in a terminal window.' ;;
        system_end)         _ts=system _ta=end _tp=name _tk=string _th=df _tt='system end NAME' _td='End a program: its processes and everything they started. Unsaved work is lost.' ;;
        system_force)       _ts=system _ta=force _tp=name _tk=string _th=df _tt='system force NAME' _td='Force what an end left running to end at once. Offered only after an end that did not finish. Unsaved work is lost.' ;;
        undo_all)          _ts=undo _ta=all _th='' _tt='undo' _td='Take the last thing done back.' ;;
        *) return 1 ;;
    esac
}
tool_spec_files() {   # the files tools
    case $1 in
        files_browse)      _ts=files _ta=browse _tp=path _tk=path _th=ifo _tt='files browse PATH' _td='Open a folder in the system file manager, for anything beyond the steps here. path is a row'"'"'s own path, exactly as written.' ;;
        files_open)        _ts=files _ta=open _tp=path _tk=path _th=ifow _tt='files open PATH' _td='Open a file with the app that opens its kind. path is a row'"'"'s own path, exactly as written.' ;;
        files_install)     _ts=files _ta=install _tp=path _tk=path _th=owp _tt='files install PATH' _td='Install a downloaded package file in a terminal window, after a typed yes and the password: a person'"'"'s Enter on its row in a folder, never a plan.' ;;
        files_app)         _ts=files _ta=app _tp=path _tk=path _th=ifow _tt='files app PATH' _td='Open a file in the app the system assigns to its kind, a folder in the system file manager. path is a row'"'"'s own path, exactly as written.' ;;
        files_show)        _ts=files _ta=show _tp=path _tk=path _th=rif _tt='files show PATH' _td='The first lines of a text file. path is a row'"'"'s own path, exactly as written.' ;;
        files_play)        _ts=files _ta=play _tp=path _tk=path _te='at:seconds x:pixels y:pixels w:pixels h:pixels' _th='' _tt='files play PATH' _td='Play a sound here, with no window, from at seconds (the start when none), until it ends or files stop; a video over the box x, y, w, h of the dialog the preview drew it in. path is a row'"'"'s own path, exactly as written.' ;;
        files_stop)        _ts=files _ta=stop _th=i _tt='files stop' _td='Stop the sound files play started.' ;;
        files_job)         _ts=files _ta=job _tp=id _tk=string _th=rp _tt='files job ID' _td='How far an archive job is: a person looking at its row.' ;;
        files_job_stop)    _ts=files _ta=job-stop _tp=id _tk=string _th=p _tt='files job stop ID' _td='Stop an archive job; what it wrote is removed.' ;;
        files_attach)      _ts=files _ta=attach _tp=path _tk=path _th=rif _tt='files attach PATH' _td='A text file to ask spark about, with the next words. path is a row'"'"'s own path, exactly as written.' ;;
        files_reveal)      _ts=files _ta=reveal _tp=path _tk=path _th=ifo _tt='files reveal PATH' _td='Show a file or folder in the system file manager, its folder opened. path is a row'"'"'s own path, exactly as written.' ;;
        files_rename)      _ts=files _ta=rename _tp=path _tk=path _te='name:filename' _th='' _tt='files rename PATH' _td='Give a file or folder a new name, in its folder. path is a row'"'"'s own path, exactly as written; name the new name alone, no folder in it. Undo puts the old name back.' ;;
        files_move)        _ts=files _ta=move _tp=path _tk=path _te='to:path name?:filename there?:keep|replace replaced?:filename' _th='' _tt='files move PATH' _td='Move a file or folder into another folder. path and to are rows'"'"' own paths, exactly as written; to is a folder; name, when given, is the name it takes there, one name alone. A name there already is refused; there is what to do when the name already exists: keep both, the new one named with a number (notes 2.md), or replace, the one there put in the trash first. Undo moves it back, under its old name.' ;;
        files_copy)        _ts=files _ta=copy _tp=path _tk=path _te='to:path name?:filename there?:keep|replace' _th='' _tt='files copy PATH' _td='Copy a file or folder into another folder. path and to are rows'"'"' own paths, exactly as written; to is a folder; name, when given, is the name it takes there, one name alone. A name there already is refused; there is what to do when the name already exists: keep both, the new one named with a number (notes 2.md), or replace, the one there put in the trash first. Undo trashes the copy.' ;;
        files_extract)     _ts=files _ta=extract _tp=path _tk=path _te='to?:path' _th='' _tt='files extract PATH' _td='Extract an archive (zip, tar, gz, and 7z or rar where bsdtar is installed) into a new folder beside it, named after it; one folder at its top lands as it is, and a name there already gets a number (photos 2). to, when given, is the folder it goes in instead. An archive with a password, a path or link that leaves its folder, or a size far past its own is refused, and nothing is overwritten. path is a row'"'"'s own path, exactly as written. Undo trashes what was made.' ;;
        files_compress)    _ts=files _ta=compress _tp=path _tk=path _te='to?:path' _th='' _tt='files compress PATH' _td='Compress a file or folder, with the others of its folder that with names, into a zip beside them: one makes NAME.zip, several FOLDER.zip, a name there already gets a number. to, when given, is the folder the zip goes in instead. A link inside is kept as a link, one that points out is left out. path is a row'"'"'s own path, exactly as written. Undo trashes the zip.' ;;
        files_trash)       _ts=files _ta=trash _tp=path _tk=path _te='replaced?:filename' _th='' _tt='files trash PATH' _td='Put a file or folder in the trash: the delete here. path is a row'"'"'s own path, exactly as written. Undo brings it back.' ;;
        files_restore)     _ts=files _ta=restore _tp=path _tk=path _te='item?:filename' _th=f _tt='files restore PATH' _td='Bring a file or folder back from the trash to the path it had: item, a trash row'"'"'s own, when given; else the newest the trash holds from path.' ;;
        files_purge)       _ts=files _ta=purge _tp=path _tk=path _te='item?:filename' _th=d _tt='files purge PATH' _td='Delete for good a file or folder in the trash: item, a trash row'"'"'s own, when given; else the newest the trash holds from path, the path it had. It cannot be brought back.' ;;
        files_empty)       _ts=files _ta=empty _th=d _tt='files empty' _td='Empty the trash of your home folder: every file and folder in it is deleted for good.' ;;
        files_sort)        _ts=files _ta=sort _tp=path _tk=path _te='by:name|kind|date|size' _th=i _tt='files sort PATH' _td='Sort a folder by name, kind, date (its last change, the newest first) or size (the largest first); its present order again reverses it. Each folder keeps its own; your downloads start with the newest first.' ;;
        files_new_folder)  _ts=files _ta=new-folder _tp=path _tk=path _te='name:filename' _th='' _tt='files new-folder PATH' _td='Make a folder inside the folder path names, with the name given. Undo trashes it.' ;;
        files_new_text)    _ts=files _ta=new-text _tp=path _tk=path _te='name:filename' _th='' _tt='files new-text PATH' _td='Make an empty text file inside the folder path names, with the name given, and open it in the app the system assigns. Undo trashes it.' ;;
        files_find)        _ts=files _ta=find _tp=words _tk=string _th=rf _tt='files find WORDS' _td='Which files and folders under your home and your drives have these words in their name; the list opens.' ;;
        files_say)         _ts=files _ta=say _tp=words _tk=string _th=rf _tt='files say WORDS' _td='Which text files under your home and your drives hold these words; the list opens.' ;;
        *) return 1 ;;
    esac
}
action_tool() {   # action_tool SECTION "ACTION [ARG]" -> _tool and _tv; false when no tool does that step
    _av=${2%% *}; _tv=''; [ "$_av" = "$2" ] || _tv=${2#* }
    case $1:$_av in apps:close|apps:focus) _tool=window_$_av; tool_spec "$_tool"; return ;; esac   # said of an app, done to its window
    case $1:$_av in bar:pad-place|bar:pad-show|bar:pad-header) _tool=pad_${_av#pad-}; tool_spec "$_tool"; return ;; bar:view|home:view) _tool=${1}_show; tool_spec "$_tool"; return ;; esac   # the pad's rows are the bar's (v0.193); a show's step is view, as a row's show is the dialog's own action
    case $1:$_av in clock:zone|clock:auto|clock:date|clock:time|clock:format|clock:week) _tool=time_$_av; tool_spec "$_tool"; return ;; esac   # time & language's steps, the time tools
    case $1:$_av in clock:timer-*|clock:stopwatch-*) _tool=${_av%%-*}_${_av#*-}; tool_spec "$_tool"; return ;; esac   # the timers' and the stopwatch's steps are the clock's, by their own names (#a5-timer)
    _tool=${1}_$_av; while case $_tool in *-*) true ;; *) false ;; esac; do _tool=${_tool%%-*}_${_tool#*-}; done   # dashes as underscores, no process
    if tool_spec "$_tool" && [ "$_ts" = "$1" ] && [ "$_ta" = "$_av" ]; then return 0; fi
    [ "$1" = theme ] && [ -z "$_tv" ] && tool_spec theme_palette || return 1   # a palette's step is its name alone
    _tool=theme_palette; _tv=$_av
}
tool_call_json() {   # tool_call_json TOOL VALUE [LINE] -> {"name", "arguments", "line"}, VALUE typed as its kind (bright stays text)
    tool_spec "$1" || return 1
    if [ "$1" = wifi_hidden ]; then
        jq -cn --arg d "$2" '{name:"wifi_hidden",arguments:{device:$d}}'; return
    fi
    jq -cn --arg n "$1" --arg p "$_tp" --arg k "$_tk" --arg v "$2" --arg l "${3:-}" --arg x "$_te" \
        '{name: $n, arguments: (if $p == "" then {} elif $x != "" then (($v | split(" ")) as $ws | {($p): $ws[0]} + ([$ws[1:][] | select(. != "") | split("=") | {(.[0]): (if .[0] == "x" or .[0] == "y" then (.[1] | tonumber) else .[1] end)}] | add // {}))
            elif ($k == "level" or $k == "delta" or $k == "alpha" or $k == "minutes" or $k == "speed" or $k == "delay") then {($p): ($v | tonumber? // $v)} else {($p): $v} end)} + (if $l == "" then {} else {line: $l} end)'
}
# bright is one string enum (spark types an argument one way); the tens
# come first, as spark's brief names an enum's first twelve
tool_json() {   # tool_json NAME -> the tool as tools/list says it
    tool_spec "$1" || return 1
    provide_person_ok || _tq=''   # credentials are never offered to the model
    _natives=null
    case $1:$_ts in firewall_read:*) ;; *:vpn|*:firewall)   # the contract's schemas once for a list of its tools, kept while the list is made
        [ "${_natives_of:-}" = "$_ts" ] || { _natives_all=$(python3 -I "$REPO/lib/${_ts}_contract.py" schemas) || return 1; _natives_of=$_ts; }
        _natives=$_natives_all ;;
    esac
    jq -cn --argjson natives "$_natives" --arg n "$1" --arg t "$_tt" --arg d "$_td" --arg p "$_tp" --arg k "$_tk" --arg q "$_tq" --arg w "$_tw" --arg h "$_th" --arg x "$_te" '
        ($natives.schema[$n]?) as $native | ($natives.output[$n]? // {}) as $vpn_output |
        if $natives != null and $native == null then empty else
        ($x | split(" ") | map(select(. != "") | split(":") | [(.[0] | rtrimstr("?")), .[1], (.[0] | endswith("?"))])) as $xs |   # name, kind, may be left out
        {name: $n, title: $t, description: $d,
         inputSchema: {type: "object",
            properties: ((if $p == "" then {} else {($p): ((
                if $k == "level" then {type: "integer", minimum: 0, maximum: 100}
                elif $k == "delta" then {type: "integer", minimum: -100, maximum: 100}
                elif $k == "bright" then {type: "string", enum: (["up", "down"] + [range(10; 101; 10) | tostring] + [range(1; 101) | select(. % 10 != 0) | tostring])}
                elif $k == "minutes" then {type: "integer", minimum: 0, maximum: 999}
                elif $k == "speed" then {type: "number", minimum: -1, maximum: 1}
                elif $k == "delay" then {type: "integer", minimum: 100, maximum: 2000}
                elif $k == "alpha" then {type: "number", minimum: 0, maximum: 1}
                elif $k == "path" then {type: "string", minLength: 2, maxLength: 4096, format: "path"}
                elif $k == "art" then {type: "string", minLength: 2, maxLength: 4096, description: "a whole path, or none"}
                elif $k == "color" then {type: "string", format: "color", minLength: 1, maxLength: 40, description: "#rrggbb or a color'"'"'s name"}
                elif ($k | contains("|")) then {type: "string", enum: ($k | split("|"))}
                else {type: "string", minLength: 1, maxLength: 256} end) + (if $w == "" then {} else {description: $w} end))} end)
              + (if $q == "" then {} else {($q): ({type: "string", format: "password", maxLength: 256} + (if $n == "storage_connect" then {minLength: 0} else {} end))} end)   # a guest share, or one the keyring knows, needs none
              + ([$xs[] | {(.[0]): (if .[1] == "text" then {type: "string", maxLength: 40, description: "two or three words from the request"} elif .[1] == "coordinate" then {type: "integer", minimum: -65535, maximum: 65535} elif .[1] == "scale" then {type: "string", pattern: "^[0-9]+([.][0-9]+)?$", maxLength: 16} elif .[1] == "mode" then {type: "string", pattern: "^[0-9]{2,5}x[0-9]{2,5}(@[0-9]{1,4}([.][0-9]{1,3})?Hz)?$"} elif .[1] == "token" then {type: "string", pattern: "^[0-9a-f]{16}$", description: "Exact pending display trial"} elif .[1] == "net" then {type: "string", pattern: "^[A-Za-z0-9.,:/-]{1,128}$", description: "Value for the selected IP family; gateway may be none and DNS may be auto"} elif .[1] == "port" then {type: "string", pattern: "^[A-Za-z0-9_.:-]+$", maxLength: 80} elif .[1] == "name" then {type: "string", minLength: 1, maxLength: 40, description: "the new name"} elif .[1] == "filename" then {type: "string", minLength: 1, maxLength: 255, description: "one name, no slash"} elif .[1] == "path" then {type: "string", minLength: 2, maxLength: 4096, format: "path"} elif .[1] == "art" then {type: "string", minLength: 2, maxLength: 4096, description: "a whole path, or none"} elif .[1] == "color" then {type: "string", format: "color", minLength: 1, maxLength: 40, description: "#rrggbb or a color'"'"'s name"} elif .[1] == "seconds" then {type: "number", minimum: 0, maximum: 86400, description: "where to start, in seconds"} elif .[1] == "pixels" then {type: "integer", minimum: 0, maximum: 65535, description: "pixels from the corner of the dialog"} elif .[1] == "secret" then {type: "string", format: "password", minLength: 1, maxLength: 1024} elif .[1] == "user" then {type: "string", minLength: 0, maxLength: 64, description: "the user name on the server; empty for a guest or the saved one"} elif .[1] == "choice" then {type: "string", pattern: "^[A-Za-z0-9_.+-]{1,64}$", description: "one of the values the printer page lists"} elif .[1] == "ppd" then {type: "string", pattern: "^[!-~]{1,256}$", description: "an installed driver as lpinfo -m names it"} else {type: "string", enum: (.[1] | split("|"))} end)}] | add // {})),
            required: ((if $p == "" then [] else [$p] end) + [$xs[] | select(.[1] != "text" and .[1] != "seconds" and .[1] != "pixels" and (.[2] | not)) | .[0]]), additionalProperties: false},
         outputSchema: {type: "object", properties: {status: {type:"string", enum:["succeeded","failed","cancelled","partial","unconfirmed"]}, receipt: {type: "string"}, opened: {type: "boolean"}, attach: {type: "string"}, open: {type: "string"}, view: {type: "string"}, lit: {type: "string"}, rows: {type: "object"},
            effect: {type: "object", properties: {kind: {type: "string"}, operation: {type: "string"}, id: {type: "string"}, title: {type: "string"}, localTime: {type: "string"}, level: {type: "integer"}, muted: {type: "boolean"}}, required: ["kind", "operation", "id", "title"], additionalProperties: false},
            undo: {type: "object", properties: {name: {type: "string"}, arguments: {type: "object"}}, required: ["name", "arguments"]},
            palette: {type: "object", additionalProperties: {type: "string"}}, transitions: {type: "string"}},
            anyOf: [{type:"object", required:["status","receipt"], properties:{status:{type:"string",enum:["failed","cancelled","partial","unconfirmed"]}}},
                {type:"object", properties:{status:{type:"string",enum:["succeeded"]}}, required: (if $n == "notes_add" or $n == "notes_append" or ($n | startswith("reminders_")) or ($n | test("^(output|microphone)_(volume|adjust|mute|unmute)$")) then ["receipt", "effect"] elif $n == "window_focus" or $n == "window_close" then ["effect"] else [] end)}], additionalProperties: false},
         annotations: {title: $t, readOnlyHint: ($h | contains("r")), destructiveHint: ($h | contains("d")), idempotentHint: ($h | contains("i")), openWorldHint: false}}
         | if $native != null then .inputSchema=$native else . end
         | if ($n | startswith("firewall_")) then .outputSchema.properties += {operation:{type:"string",pattern:"^[0-9a-f]{64}$"}, recovery:{type:"string",pattern:"^[0-9a-f]{64}$"}, phase:{type:"string",enum:["trial","confirmed","recovered","reconciled","adopted"]}} else . end
         | if ($n | startswith("vpn_prepare_")) then .outputSchema.properties += $vpn_output
             | .outputSchema.anyOf[1].required = ["status","receipt","prepared","review"] else . end
         | if ($h | contains("o")) then ._meta = {"spark-shell/opens": true} else . end
         | if ($h | contains("w")) then ._meta += {"spark-shell/decides": true} else . end   # it says first whether it opens: the dialog steps aside at its word (files_launch)
         | if ($h | contains("a")) then ._meta = ((._meta // {}) + {"spark-shell/approval": true}) else . end
         | if ($h | contains("p")) then ._meta = ((._meta // {}) + {"spark-shell/person": true}) else . end
         | if ($n | test("^display_(mode|scale|transform|restore)$")) then .outputSchema.properties as $o
             | .outputSchema.properties.trial = {type: "object", properties: {said: {type: "string"}, seconds: {type: "integer", minimum: 1, maximum: 60}, keep: $o.undo, back: $o.undo}, required: ["said", "seconds", "keep", "back"], additionalProperties: false} else . end
         | if $n == "files_compress" then .inputSchema.properties.with = {type:"array", maxItems:1000, items:{type:"string", minLength:2, maxLength:4096, format:"path"}, description:"more files and folders of the folder path is in, each its row'"'"'s own path"} else . end
         | if ($n | test("^files_(rename|move|trash)$")) then .inputSchema.properties.expected = {type:"string",pattern:"^[0-9a-f]{64}$",description:"File version from an undo receipt; refuse later changes"} else . end
         | if $n == "notes_append" then .inputSchema = {type:"object", properties:{name:{type:"string", minLength:1, maxLength:4096, description:"The note'"'"'s path in the notes folder"}, text:{type:"string", minLength:1, maxLength:16384, contentMediaType:"text/plain", description:"Text to append; spaces and line breaks are preserved"}}, required:["name","text"], additionalProperties:false} else . end end'
}
provide_tools() {   # provide_tools SECTION -> the section's tools as one JSON array; a person's step (p) to the dialog alone
    for _n in $PROVIDE_TOOLS $PROVIDE_DIALOG_TOOLS; do tool_spec "$_n" && [ "$_ts" = "$1" ] && { provide_person_ok || case $_th in *p*) false ;; esac; } && tool_json "$_n"; done | jq -cs .
}
# A protected step requires an exact grant on a native inherited socket. Client labels are untrusted.
# Filtering discovery is a convenience; provide_call checks every protected execution.
PROVIDE_CLIENT=''
provide_person_init() {
    PROVIDE_PERSON=''; PROVIDE_PYTHON=''
    _auth_runtime=$(python3 -I "$REPO/lib/authorization.py" available 2>/dev/null) || _auth_runtime=''
    case $_auth_runtime in available) PROVIDE_PERSON=1; PROVIDE_PYTHON=1 ;; python) PROVIDE_PYTHON=1 ;; esac
}
provide_python_ok() { [ "${PROVIDE_PYTHON:-}" = 1 ]; }
provide_person_clear() { PROVIDE_PERSON=''; }
provide_person_ok() { [ "${PROVIDE_PERSON:-}" = 1 ]; }
provide_authorize() {   # ID NAME ARGUMENTS -- one exact, single-use grant outside the model's channel
    provide_person_ok || return 1
    _authorized=$(printf '%s' "$3" | jq -c --argjson id "$1" --arg n "$2" '{id:$id,name:$n,arguments:.}' \
        | python3 -I "$REPO/lib/authorization.py") || return 1
    [ "$_authorized" = authorized ]
}
# ROW_KINDS: a jq definition, kinded, that gives each row of a rows resource that says no kind the one its fields make
# it, as the dialog reads them (#a6-home-redesign): a switch, a step's choice or amount, a note, a fact, a row that goes
# to a page, asks for words or acts. A section's read runs it in the jq that writes its answer: no process more.
ROW_KINDS='def kinded: (.kinds // {}) as $k
        | def has_words: [.columns[]? | strings | select(. != "")] | length > 0;
          def key_ok: (.key | type) == "string" and (.key | test("^[A-Za-z0-9+ .]{1,24}$"));
          def page_ok: (.page | type) == "string" and (.page | startswith("spark-shell://"));
          def guess: ($k[.kind // ""] // {}) as $of
            | (.tool // $of.tool) as $tool
            | (if (.more | type) == "array" then .more else ($of.more // []) end) as $more
            | (($tool != null) or .children != null or .step != null or .switch != null or .place != null or .screens != null
               or ($more | length > 0) or .back == true or page_ok) as $acts
            | if .switch != null then "switch"
              elif .step != null then (if .step.kind == "amount" then "amount" else "choice" end)
              elif .muted == true and $tool == null and ($more | length == 0) and .pick == null and .children == null
                   and ((.columns // []) | length == 0) and (key_ok | not) and .screens == null then "note"
              elif ($acts | not) and .muted != true and (key_ok | not) and has_words then "fact"
              elif .children != null or .pick != null or page_ok or ($tool == null and ($more | length > 0)) then "goes"
              elif ($tool.ask // [] | length > 0) then "text"
              elif $tool != null or .back == true or .place != null then "does"
              else "fact" end;
        if (.rows | type) == "array" then .rows |= map(if .row_kind == null then .row_kind = guess else . end) else . end;'
provide_rows() {   # provide_rows SECTION -> the rows resource: {"title", "state", "rows": [{"id", "sign", "text", "tool", "more", "columns", "children", "group"}], "short": [ID]}; a tool may carry "ask", the arguments the host asks for
    [ "$1" != vpn ] || { provide_vpn_rows; return; }
    [ "$1" != clipboard ] || { provide_clipboard_rows; return; }
    # network discovery's switch on network too, after the firewall's rows and a gap: one setting, one step, two pages
    [ "$1" != firewall ] || { provide_firewall_rows | jq -c --argjson d "$(discovery_row firewall)" '.rows += $d'; return; }
    [ "$1" != display ] || { provide_display_rows; return; }
    [ "$1" != printers ] || { provide_printers_rows; return; }
    [ "$1" != clock ] || [ "${2:-}" = settings ] || { provide_clock_rows; return; }
    [ "$1" != about ] || { provide_about_rows; return; }
    [ "$1" != system ] || { provide_system_rows; return; }
    [ "$1" != files ] || { provide_files_rows; return; }
    [ "$1" != passwords ] || { provide_vault_rows; return; }
    [ "$1" != accounts ] || { provide_accounts_rows; return; }
    THEME_ENUM_NOW=''; [ "$1" != theme ] || THEME_ENUM_NOW=$(theme_enum)   # the palette names once for this read, not once a row
    WIFI_TOOL_READ=''; [ "$1" != wifi ] || { WIFI_TOOL_NOW=$(wifi_tool); WIFI_TOOL_READ=1; }   # the wifi manager once for this read
    ROWS_READ=$TMP/once; read_once_end   # asked once a read; none left from a read cut short
    _pr_keys='{}'; case $1 in window|power) _pr_keys=$(python3 -I "$REPO/lib/home.py" map "$(wm_config_template)" | jq -c 'map_values(split("+") | map(if . == "Escape" then "Esc" elif test("^[a-z]$") then ascii_upcase else . end) | join("+"))') ;; esac   # a chip spells a key as the key row does: Esc, a letter a capital (group four)
    case $1 in window|layout) win_facts > "$TMP/win.facts"; WIN_FACTS_READ=1 ;; esac   # the tree read once a read
    printf '{}' > "$TMP/rows.chips"; _pr_size=''; _pr_anim=''; _pr_trn=0; _pr_tr=''; _pr_given='{}'
    if [ "$1" = theme ]; then
        theme_chips theme > "$TMP/rows.chips"; _pr_size=$(look_font_size); _pr_anim=$(anim_now)
        _pr_trn=$(transparency_of "$ALPHA"); if [ "$_pr_trn" -eq 0 ]; then _pr_tr=off; else _pr_tr="$_pr_trn%"; fi
        _pr_td=$(theme_dir "${THEME:-}")   # what the theme itself gives the font and the icon set: the first value of each, in its own look
        _pr_given=$(jq -cn --arg face "$(theme_value_of TEXT_FACE "${THEME:-}" "$_pr_td")" --arg family "$(theme_value_of GLYPH_FAMILY "${THEME:-}" "$_pr_td")" '{face: $face, family: $family}')
    fi
    [ "$1" != theme ] || [ -s "$TMP/theme.type" ] || appearance_type > "$TMP/theme.type"   # what each typeface and family looks like: once for the provider's life
    _pr_type='{}'; [ ! -s "$TMP/theme.type" ] || IFS= read -r _pr_type < "$TMP/theme.type"
    _pr_layouts='{"values":[],"at":0}'; [ "$1" != keyboard ] || _pr_layouts=$(kb_values) || _pr_layouts='{"values":[],"at":0}'   # the layout pick's values: every layout here
    _pr_input='{}'; _pr_speeds='{}'; case $1 in keyboard|mouse|touchpad) _pr_input=$(input_json); _pr_speeds=$(jq -cn --arg s "$POINTER_SPEEDS" '[$s | split(" ")[] | split(":") | {key: .[0], value: .[1]}] | from_entries') ;; esac   # the input settings now, for their rows' steps
    _pr_mods='{}'; [ "$1" != bar ] || [ -n "$(sparkbar_no_pins number)" ] || _pr_mods=$(arrange_rows | jq -Rn '[inputs | split("\t") | {key: ("bar:row:module-" + .[0]), value: {name: .[0], value: .[3], level: (.[4] == "1"), movable: (.[5] == "1"), page: (.[6] // "")}}] | from_entries') || _pr_mods='{}'   # the bar's modules, by their rows
    _pr_tedge=''; [ "$1" != bar ] || case $BAR_POSITION:$BAR_TRAY in left:yes|right:yes) sparkbar_integrated_ready || _pr_tedge=$(tl 'the tray stays on the %s edge' "$(tl "$(bar_horizontal)")") ;; esac   # the tray with the bar at a side: its row's reason
    _pr_pad='{}'; [ "$1" != bar ] || _pr_pad=$(jq -cn --arg place "${WINPAD_PLACE:-bar}" --arg width "${WINPAD_WIDTH:-0}" --arg side "${WINPAD_SIDE_WIDTH:-36}" --arg height "${WINPAD_HEIGHT:-0}" --arg view "${PAD_SHOW:-icons}" --arg band "${WINPAD_BAND:-off}" '{place: $place, width: $width, side: $side, height: $height, view: $view, band: $band}')   # the pad's keys, for its rows' steps
    _pr_home='{}'; [ "$1" != home ] || _pr_home=$(jq -cn --arg semantic "$DIALOG_SEMANTIC" --arg attach "$DIALOG_ATTACH" --arg types "$DIALOG_ATTACH_TYPES" --arg model "$DIALOG_MODEL" --arg clipboard "$CLIPBOARD_HISTORY" --arg previews "$DIALOG_PREVIEWS" --arg spark "$(spark_bin)" '{semantic: $semantic, attach: $attach, types: $types, model: $model, clipboard: $clipboard, previews: $previews, spark: $spark}')
    _pr_clock=false; [ "$1" != theme ] || [ "$DISPLAY_SAVER" != art ] || [ "$(art_of "${THEME:-none}" | jq -r .clock 2>/dev/null)" = false ] || _pr_clock=true   # the clock over the art, as idle_clock reads it
    _pr_zones='{"values":[],"at":0}'; _pr_langs='[]'
    if [ "$1" = clock ]; then   # the time zone's values, every zone here (lib/clock.py), and the languages, each by its own name
        [ "$OS" = Darwin ] || _pr_zones=$(python3 -I "$REPO/lib/clock.py" zones "${ROOT:-/}" "$(time_pref CLOCK_FORMAT 24)" "$(time_zone)" 2>/dev/null) || _pr_zones='{"values":[],"at":0}'
        [ -n "$_pr_zones" ] || _pr_zones='{"values":[],"at":0}'
        _pr_langs=$(for _lgc in en $(lang_codes | grep -vx en) auto; do
            if [ "$_lgc" = auto ]; then _lgn=$(tl 'follow the system'); [ "${LANG_UI:-auto}" = auto ] && _lgo=1 || _lgo=0
            else _lgn=$(lang_name "$_lgc"); [ "$_lgc" = "$LANG_NOW" ] && [ "${LANG_UI:-auto}" != auto ] && _lgo=1 || _lgo=0; fi
            printf '%s\t%s\t%s\n' "$_lgc" "$_lgn" "$_lgo"; done | jq -Rcn '[inputs | split("\t") | {sent: .[0], shown: .[1], now: (.[2] == "1")}]')
    fi
    _pr_time='{}'; [ "$1" != clock ] || _pr_time=$(jq -cn --arg format "$(time_pref CLOCK_FORMAT 24)" --arg week "$(time_pref WEEK_START sunday)" --arg zone "$(time_zone)" --arg auto "$(time_auto_now)" '{format: $format, week: $week, zone: $zone, auto: $auto}')
    _pr_hsz=''; [ "$1" != home ] || _pr_hsz=$(HOME_TEXT=auto home_size_now)   # auto's own size, on home's page alone
    _pr_level=''; case $1 in output) _pr_level=$(snd_out | sed -n 2p) ;; microphone) _pr_level=$(snd_mic | sed -n 4p) ;; esac   # the volume's amount row (line 074)
    _pr_bar=''; [ "$1" != bar ] || { _pr_bar=$(BAR_TEXT=auto; bar_line_font "$(font_spec)"); _pr_bar=${_pr_bar##* }; _pr_bar=${_pr_bar%px}; _pr_bar=${_pr_bar%%.*}; }   # auto's own size, whatever size is in use
    _asks='[]'
    if [ "$1" = wifi ] && [ -n "$(wifi_tool)" ]; then   # a secured network not saved yet: its password is asked, masked
        _asks=$(wifi_access_points | jq -cs 'if length == 1 and (.[0] | type) == "array" then [.[0][] | select(.mutable and .security != "open") | .id] else [] end' 2>/dev/null) || _asks='[]'
    fi
    _pr_signal=''; if [ "$1" = wifi ] && [ -n "$(wifi_tool)" ] && [ -n "$(wifi_connected)" ]; then _pr_signal=$(bar_wifi_pct); _pr_signal=${_pr_signal%% *}; fi   # the network in use: its signal, the header's icon
    PANEL_FACTS=1   # a fact is a name and its value on home's page; the panel's list and the model's brief keep their lines (line 154)
    _pr_network='{}'; _pr_full=$TMP/rows.network; rm -f "$_pr_full"
    case $1 in wired|wifi)   # the whole list read once: the short form and the page from it (nmcli, ip each time)
        ( panel_rows "$1" full ) > "$_pr_full" || : ;;   # as the pipelines it replaced: its own shell, its status not ours
    esac
    panel_rows "$1" | rows_plain | while IFS="$TAB" read -r _m _t _a _x; do case $1:$_a in 'layout:rename '*|'power:battery-'*) continue ;; esac; provide_row_line "$1" "$_m" "$_t" "$_a" "$_x"; done > "$TMP/rows.short"   # the short form, and a more row that opens the rest
    { if [ -s "$_pr_full" ]; then rows_plain < "$_pr_full"; else panel_rows "$1" full | rows_plain; fi | while IFS="$TAB" read -r _m _t _a _x; do case $1:$_a in 'window:close '*|'layout:rename '*) continue ;; esac; provide_row_line "$1" "$_m" "$_t" "$_a" "$_x"; done
        grep "^$1:more$US" "$TMP/rows.short" || :; } \
        | jq -Rn --arg s "$1" --arg u "spark-shell://$1/rows" --arg st "$(provide_title "$1")" --arg signal "$_pr_signal" --rawfile short "$TMP/rows.short" '
            [inputs | split("\u001f") | {id: .[0], sign: .[1], text: .[2], tool: (if .[3] == "" then null else {name: .[3], arguments: (.[4] | fromjson)} end), more: [],
                columns: ((.[5] // "") | split("|") | .[1:2] | map(select(. != ""))),
                children: (if .[0] == ($s + ":more") then $u else null end), group: ((.[5] // "") | split("|") | .[0] | if . == "" or . == null then null else . end)}
                + ((.[5] // "") | split("|") | .[2] // "" | if . == "" then {} else {date: .} end)
                + ((.[5] // "") | split("|") | .[5] // "" | if test("^[0-9]+$") then {signal: tonumber} else {} end)   # a Wi-Fi network: its signal, 0 to 100
                + ((.[5] // "") | split("|") | .[6] // "" | if . == "lock" then {lock: true} else {} end)   # and the lock of one that asks a password
                + (if $s == "notes" and .[3] == "notes_open" then {end: true, object: true} elif $s == "reminders" and ((.[5] // "") | split("|") | .[2] // "") != "" then {object: true} else {} end)   # a note: its time at the end of its row (v0.169); a reminder: when, at the stop, as a value (group six); each an object, lit by a click (the click rule)
                + (if .[3] == "window_focus" or .[3] == "layout_open" then {object: true} else {} end)   # a window, a layout: objects of the workspace place
                + (if (($s == "power" and ((.[5] // "") | startswith("battery|") | not)) or $s == "reminders" or (.[0] | endswith(":row:why")) or ($s == "wifi" and (.[0] | endswith(":row:looking")))) and .[3] == "" and .[1] == "blank" and .[0] != ($s + ":more") then {muted: true} else {} end)   # what cannot be done or is not there is said, muted
                + (if $s == "media" and .[3] == "media_player" then (.[4] | fromjson) as $a | ((.[5] // "") | split("|") | .[3] // "") as $k
                    | {tool: {name: .[3], arguments: $a, said: $a.to}, more: [{name: .[3], arguments: ($a + {to: "stop"}), said: "stop"}], row_kind: "does"}
                    + (if $k == "skip" then {skip: {previous: {name: .[3], arguments: ($a + {to: "previous"})}, next: {name: .[3], arguments: ($a + {to: "next"})}}} else {} end)
                  else {} end)   # a player: Enter plays or pauses it, Left and Right skip where it can, stop is an action (group two)
                + (if $s == "scanners" and .[3] == "scanners_photo" then {more: [{name: "scanners_photo", arguments: ((.[4] | fromjson) + {format: "png"}), said: "scan as png"}]} else {} end)   # the PNG of a photo is a step; Enter keeps the JPEG
                + (if $s == "reminders" then ((.[5] // "") | split("|") | .[3] // "") as $id |
                    if ($id | startswith("spark-shell-")) then {more: ((if .[3] == "reminders_done" then [] else [{name:"reminders_done", arguments:{name:$id}, said:"mark done"}] end) + [{name:"reminders_snooze", arguments:{name:$id}, said:"snooze 10 minutes"}, {name:"reminders_delete", arguments:{name:$id}, said:"remove"}])} else {} end   # done once: a row whose Enter is done lists it there
                   else {} end)] as $rows
            | {title: (if $s == "reminders" then "calendar" else $s end), state: $st, rows: $rows, short: ($short | split("\n") | map(select(. != "") | split("\u001f")[0]))}
            + (if $signal == "" then {} else {signal: ($signal | tonumber)} end)' \
        | jq -c --slurpfile T "$(lang_json)" --arg pt "${LANG_POINT:-.}" --argjson desktopkeys "$_pr_keys" --argjson speeds "$_pr_speeds" --argjson layouts "$_pr_layouts" --arg sub "${2:-}" --argjson zones "$_pr_zones" --argjson langs "$_pr_langs" --arg s "$1" --argjson asks "$_asks" --argjson network "$_pr_network" --arg types "$WALL_TYPES" --slurpfile chipf "$TMP/rows.chips" --arg size "$_pr_size" --arg anim "$_pr_anim" --arg pointer "${POINTER:-default}" --arg barshow "$BAR_SHOW" --arg own "${THEME_OWN:-}" --arg homeshow "$HOME_SHOW" --arg hometext "$HOME_TEXT" --arg homesize "$_pr_hsz" --arg spacing "$DIALOG_SPACING" --arg family "$GLYPH_FAMILY" --arg face "$(face_word "${FONT%%:*}" || :)" --arg motion "$WALLPAPER_MOTION" --argjson trn "$_pr_trn" --argjson given "$_pr_given" --arg tr "$_pr_tr" --arg bartext "$BAR_TEXT" --arg barws "$BAR_WORKSPACES" --arg barsize "$_pr_bar" --argjson input "$_pr_input" --arg tray "$BAR_TRAY" --arg trayedge "$_pr_tedge" --arg barmotion "$BAR_MOTION" --argjson pad "$_pr_pad" --argjson home "$_pr_home" --argjson time "$_pr_time" --arg level "$_pr_level" --arg tick "$PANEL_TICK" --argjson clock "$_pr_clock" --argjson barmods "$_pr_mods" --argjson type "$_pr_type" '
        def tr: ($T[0][.] // .);
        def trf($a): tr | sub("%s"; $a);
        # one choice on three pages (#a5-cascade, line 25 of the corrections): the name "show", one line, and three steps, icons, names and
        # the theme step, the last lit while it follows; then its sentence says what the theme gives, never the row itself (rule 5)
        def show_row($now; $key; $tool; $arg): (($own | split(" ") | index($key)) != null) as $mine
            | .step = {values: [{shown: ("icons" | tr), sent: "icons"}, {shown: ("names" | tr), sent: "names"}, {shown: ("the theme\u0027s" | tr), sent: "theme"}],
                       at: (if $mine then ((["icons", "names"] | index($now)) // 0) else 2 end),
                       set: {name: $tool, arguments: {}}, key: $arg, words: ["back", "next"], kind: "pick"} | .row_kind = "choice"
            | .columns = [] | (if $mine then . else .line = ("the theme gives %s" | trf($now | tr)) end);
            $chipf[0] as $chips | .rows |= map(
                (if $s == "theme" and ((.group // "") | test("^(dark|light|custom)$")) and $chips[.text] != null then .chip = $chips[.text] else . end)
                | (if $s == "theme" and ((.group // "") | test("^(dark|light)$")) and (.tool.name // "") == "theme_palette"
                   then .quiet = true | .look = {name: "theme_preview", arguments: {name: .tool.arguments.name}} else . end)   # kept in place, looked at while lit
                | (if $s == "theme" and .id == "theme:row:text-size" then
                     ((($size | tonumber? // 12) | if . < 6 then 6 elif . > 40 then 40 else . end) - 6) as $at
                     | .step = {values: [range(6; 41) | tostring | {shown: ., sent: .}], at: $at, set: {name: "theme_text", arguments: {}}, key: "size", words: ["smaller", "bigger"], kind: "look", look: "size"} | .row_kind = "choice"
                   elif $s == "theme" and .id == "theme:row:transparency" then   # a plain scale of amounts, the one in use among them; the way back to the theme is its action
                     (([0, 10, 20, 30, 40, 50] + [$trn]) | unique) as $v | (($own | split(" ") | index("ALPHA")) != null) as $mine
                     | .step = {values: [$v[] | {shown: (if . == 0 then "off" else "\(.)%" end), sent: tostring}], at: ($v | index($trn)), set: {name: "theme_transparency", arguments: {}}, key: "amount", words: ["less", "more"], kind: "amount"} | .row_kind = "amount"
                   elif $s == "theme" and .id == "theme:row:clock" then .switch = {on: $clock, turn_on: {name: "theme_clock", arguments: {to: "on"}}, turn_off: {name: "theme_clock", arguments: {to: "off"}}} | .row_kind = "switch"
                   elif $s == "bar" and .id == "bar:row:show" then   # one choice on three pages (#a5-cascade): icons or names, the same two words
                     show_row($barshow; "BAR_SHOW"; "bar_show"; "to") | del(.line)   # its third step says the theme: no line beside it
                   elif $s == "bar" and .id == "bar:row:motion" then .switch = {on: ($barmotion != "no"), turn_on: {name: "bar_motion", arguments: {state: "on"}}, turn_off: {name: "bar_motion", arguments: {state: "off"}}} | .row_kind = "switch"
                   elif $s == "bar" and .id == "bar:row:pad-place" then   # the place of the pad: on the bar, or an edge at the place along it it has, else its middle; free where it is
                     ($pad.place | split(" ")) as $w | ($pad | {width, side, height}) as $size
                     | ([{shown: "on the bar", sent: "bar"}] + (["top", "bottom", "left", "right"] | map(. as $e | {shown: ., sent: (if $w[0] == $e then $pad.place else $e + " center" end)}))
                        + (if $w[0] == "free" then [{shown: "free", sent: $pad.place}] else [] end)) as $v
                     | .step = {values: $v, at: (($v | map(.sent) | index($pad.place)) // 0), set: {name: "pad_place", arguments: $size}, key: "place", words: ["back", "next"], kind: "pick"} | .row_kind = "choice"
                   elif $s == "bar" and (.id == "bar:row:pad-width" or .id == "bar:row:pad-side" or .id == "bar:row:pad-height") then   # a size in pixels, the one in use kept among them
                     (.id | ltrimstr("bar:row:pad-")) as $k | ($pad[$k] | tonumber? // 0) as $cur
                     | ((if $k == "width" then [0, 240, 360, 480, 720, 960] elif $k == "side" then [36, 72, 108, 144] else [0, 72, 108, 144, 216] end) + [$cur] | unique) as $nums
                     | ($pad | {place, width, side, height} | del(.[$k])) as $rest
                     | .step = {values: [$nums[] | {shown: (if . == 0 and $k == "width" then "full" elif . == 0 then "as needed" else (tostring as $t | "%s px" | trf($t)) end), sent: tostring}],
                                at: ($nums | index($cur)), set: {name: "pad_place", arguments: (($rest | with_entries(select(.key != "place"))) + {place: $pad.place})}, key: $k, words: ["less", "more"], kind: "amount"} | .row_kind = "amount"
                   elif $s == "bar" and .id == "bar:row:pad-show" then
                     show_row($pad.view; "PAD_SHOW"; "pad_show"; "to")
                   elif $s == "bar" and .id == "bar:row:pad-band" then .switch = {on: ($pad.band == "on"), turn_on: {name: "pad_header", arguments: {state: "on"}}, turn_off: {name: "pad_header", arguments: {state: "off"}}} | .row_kind = "switch"
                   elif $s == "home" and .id == "home:row:show" then
                     show_row($homeshow; "HOME_SHOW"; "home_show"; "to") | del(.line)   # its third value says the theme: no line beside it
                   elif $s == "home" and .id == "home:row:app-spacing" then
                     ["none", "groups", "rows"] as $v
                     | .step = {values: [$v[] | {shown: ., sent: .}], at: (($v | index($spacing)) // 1), set: {name: "home_spacing", arguments: {}}, key: "to", words: ["back", "next"], kind: "pick"} | .row_kind = "choice"
                   elif $s == "home" and (.id == "home:row:semantic" or .id == "home:row:attach" or .id == "home:row:model" or .id == "home:row:clipboard" or .id == "home:row:previews") then
                     (.id | ltrimstr("home:row:")) as $k
                     | .switch = {on: ($home[$k] != "no"), turn_on: {name: ("home_" + $k), arguments: {state: "on"}}, turn_off: {name: ("home_" + $k), arguments: {state: "off"}}} | .row_kind = "switch"
                   elif $s == "home" and .id == "home:row:types" then .columns = [$home.types] | .end = true | .tool = {name: "home_types", arguments: {}, ask: ["types"]}   # a typed value at the stop, as every typed row
                   elif $s == "theme" and .id == "theme:row:icon-set" then
                     (["stone", "star", "banner"]) as $v | (($own | split(" ") | index("GLYPH_FAMILY")) != null) as $mine   # what the theme gives first, in its own glyphs
                     | .step = {values: ([{shown: ("the theme\u0027s" | tr), sent: "theme"} + ($type[$given.family // ""] // {})] + [$v[] | {shown: ., sent: .} + ($type[.] // {})]),
                                at: (if $mine then (($v | index($family) // 0) + 1) else 0 end), set: {name: "theme_family", arguments: {}}, key: "to", words: ["back", "next"], kind: "look", look: "signs"} | .row_kind = "choice"
                   elif $s == "theme" and .id == "theme:row:font" and $face != "" then
                     (["neon", "argon", "xenon", "radon", "krypton"]) as $v | (($own | split(" ") | index("TEXT_FACE")) != null) as $mine   # what the theme gives first, in its own face
                     | .step = {values: ([{shown: ("the theme\u0027s" | tr), sent: "theme"} + ($type[$given.face // ""] // {})] + [$v[] | {shown: ., sent: .} + ($type[.] // {})]),
                                at: (if $mine then (($v | index($face) // 0) + 1) else 0 end), set: {name: "theme_face", arguments: {}}, key: "to", words: ["back", "next"], kind: "look", look: "face"} | .row_kind = "choice"
                   elif $s == "theme" and .id == "theme:row:font" then .columns = ["yours"]   # a face of your own: no step
                   elif $s == "theme" and .id == "theme:row:gallery-online" then .switch = {on: true, turn_on: {name: "theme_online", arguments: {to: "on"}}, turn_off: {name: "theme_online", arguments: {to: "off"}}} | .row_kind = "switch"
                   elif $s == "theme" and .id == "theme:row:wallpaper-motion" then .switch = {on: ($motion == "on"), turn_on: {name: "theme_motion", arguments: {to: "on"}}, turn_off: {name: "theme_motion", arguments: {to: "off"}}} | .row_kind = "switch"
                   elif $s == "bar" and .id == "bar:row:size" then   # auto first, with its own size, then every size: one list whatever is in use
                     (($barsize | tonumber? // 11) | if . < 6 then 6 elif . > 40 then 40 else . end) as $a
                     | ([{shown: ("auto %s" | trf($a | tostring)), sent: "auto"}] + [range(6; 41) | tostring | {shown: ., sent: .}]) as $v
                     | .step = {values: $v, at: (($v | map(.sent) | index($bartext)) // 0), set: {name: "bar_size", arguments: {}}, key: "size", words: ["smaller", "bigger"], kind: "look", look: "size"} | .row_kind = "choice"
                   elif $s == "home" and .id == "home:row:size" then   # auto first, with the text size, then every size, as on the bar page
                     (($homesize | tonumber? // 12) | if . < 6 then 6 elif . > 40 then 40 else . end) as $a
                     | ([{shown: ("auto %s" | trf($a | tostring)), sent: "auto"}] + [range(6; 41) | tostring | {shown: ., sent: .}]) as $v
                     | .step = {values: $v, at: (($v | map(.sent) | index($hometext)) // 0), set: {name: "home_size", arguments: {}}, key: "size", words: ["smaller", "bigger"], kind: "look", look: "size"} | .row_kind = "choice"
                   elif $s == "bar" and .id == "bar:row:workspaces" then
                     ([range(1; 11) | tostring]) as $v
                     | .step = {values: [$v[] | {shown: ., sent: .}], at: (($v | index($barws)) // 4), set: {name: "bar_workspaces", arguments: {}}, key: "count", words: ["fewer", "more"], kind: "amount"} | .row_kind = "amount"
                   elif $s == "bar" and .id == "bar:row:tray" then .switch = {on: ($tray == "yes"), turn_on: {name: "bar_tray", arguments: {state: "on"}}, turn_off: {name: "bar_tray", arguments: {state: "off"}}} | .row_kind = "switch"
                     | (if $trayedge != "" then .muted = true | .line = $trayedge else . end)   # the bar at a side: the tray stays on an edge, said as the reason of the row, muted
                   elif $s == "bar" and $barmods[.id] != null then   # a module: how much of it the bar shows, a value; where it stands, a move (v0.171)
                     $barmods[.id] as $m | (if $m.level then ["hidden", "shown", "number", "gauge"] else ["hidden", "shown"] end) as $v
                     | .step = {values: [$v[] | {shown: ., sent: .}], at: (($v | index($m.value)) // 1), set: {name: "bar_module", arguments: {name: $m.name}}, key: "to", words: ["back", "next"], kind: "pick"} | .row_kind = "choice"   # a pick, two values or four (B); number is the number alone
                     | (if $m.movable then .place = {up: {name: "bar_move", arguments: {name: $m.name, to: "left"}}, down: {name: "bar_move", arguments: {name: $m.name, to: "right"}}} else . end)
                     | (if $m.page != "" then .more = ((.more // []) + [{name: "bar_settings", arguments: {name: $m.name, page: $m.page}, said: "its settings"}]) else . end)   # its own settings, a page of home (#a5-bar-module-row)
                     | (if $m.movable then .more = ((.more // []) + [(.place.up + {said: "move earlier"}), (.place.down + {said: "move later"})]) else . end)
                     # the minimized windows on the bar: their module draws nothing there and only keeps their room
                     | (if $m.name == "pad" and $pad.place == "bar" then .muted = true | .line = ("minimized windows are on the bar" | tr) else . end)
                   elif ($s == "mouse" or $s == "touchpad") and .id == ($s + ":row:speed") then   # the speed in words, a value of your own kept among them
                     ($input[($s | ascii_upcase) + "_SPEED"] | tonumber? // 0) as $cur | (([-1, -0.5, 0, 0.5, 1] + [$cur]) | unique) as $v
                     | .step = {values: [$v[] | {shown: ($speeds[tostring] // tostring | tr), sent: tostring}],
                                at: ($v | index($cur)), set: {name: ($s + "_speed"), arguments: {}}, key: "value", words: ["slower", "faster"], number: true, kind: "amount"} | .row_kind = "amount"
                   elif ($s == "mouse" or $s == "touchpad") and .id == ($s + ":row:scroll-speed") then
                     (["0.5", "1", "1.5", "2", "3"]) as $v
                     | .step = {values: [$v[] | {shown: (if . == "1" then "standard" | tr else (. + "x" | sub("[.]"; $pt)) end), sent: .}], at: (($v | index($input[($s | ascii_upcase) + "_SCROLL_SPEED"])) // 1),
                                set: {name: ($s + "_scroll_speed"), arguments: {}}, key: "value", words: ["less", "more"], kind: "amount"} | .row_kind = "amount"
                   elif ($s == "mouse" or $s == "touchpad") and .id == ($s + ":row:natural-scroll") then
                     .switch = {on: ($input[($s | ascii_upcase) + "_SCROLL"] == "on"), turn_on: {name: ($s + "_natural_scroll"), arguments: {state: "on"}}, turn_off: {name: ($s + "_natural_scroll"), arguments: {state: "off"}}} | .row_kind = "switch"
                   elif $s == "mouse" and .id == "mouse:row:acceleration" then
                     (["adaptive", "flat"]) as $v
                     | .step = {values: [$v[] | {shown: ., sent: .}], at: (($v | index($input.MOUSE_ACCEL)) // 0), set: {name: "mouse_acceleration", arguments: {}}, key: "profile", words: ["back", "next"], kind: "pick"} | .row_kind = "choice"
                   elif $s == "mouse" and .id == "mouse:row:primary-button" then
                     (["left", "right"]) as $v
                     | .step = {values: [$v[] | {shown: ., sent: .}], at: (($v | index($input.MOUSE_PRIMARY)) // 0), set: {name: "mouse_primary", arguments: {}}, key: "button", words: ["back", "next"], kind: "pick"} | .row_kind = "choice"
                   elif $s == "touchpad" and .id == "touchpad:row:tap-to-click" then
                     .switch = {on: ($input.TOUCHPAD_TAP == "on"), turn_on: {name: "touchpad_tap", arguments: {state: "on"}}, turn_off: {name: "touchpad_tap", arguments: {state: "off"}}} | .row_kind = "switch"
                   elif $s == "touchpad" and .id == "touchpad:row:right-click" then
                     (["standard", "fingers", "corners"]) as $v
                     | .step = {values: [{shown: "standard", sent: "standard"}, {shown: "two fingers", sent: "fingers"}, {shown: "bottom right corner", sent: "corners"}], at: (($v | index($input.TOUCHPAD_CLICK)) // 0),
                                set: {name: "touchpad_right_click", arguments: {}}, key: "method", words: ["back", "next"], kind: "pick"} | .row_kind = "choice"
                   elif $s == "touchpad" and .id == "touchpad:row:off-while-typing" then
                     .switch = {on: ($input.TOUCHPAD_TYPING_OFF == "on"), turn_on: {name: "touchpad_typing_off", arguments: {state: "on"}}, turn_off: {name: "touchpad_typing_off", arguments: {state: "off"}}} | .row_kind = "switch"   # pause while typing: on is the setting on
                   elif $s == "touchpad" and .id == "touchpad:row:off-with-mouse" then
                     .switch = {on: ($input.TOUCHPAD_MOUSE_OFF == "on"), turn_on: {name: "touchpad_mouse_off", arguments: {state: "on"}}, turn_off: {name: "touchpad_mouse_off", arguments: {state: "off"}}} | .row_kind = "switch"   # the same with a mouse plugged in
                   elif $s == "keyboard" and .id == "keyboard:row:repeat-delay" then
                     ($input.KEY_REPEAT_DELAY | tonumber? // 600) as $cur | (([250, 400, 600, 1000] + [$cur]) | unique) as $v
                     | .step = {values: [$v[] | {shown: (tostring as $t | "%s ms" | trf($t)), sent: tostring}], at: ($v | index($cur)), set: {name: "keyboard_repeat_delay", arguments: {}}, key: "value", words: ["sooner", "later"], number: true, kind: "amount"} | .row_kind = "amount"
                   elif $s == "keyboard" and .id == "keyboard:row:repeat-rate" then
                     ($input.KEY_REPEAT_RATE | tonumber? // 25) as $cur | (([0, 15, 25, 40, 60] + [$cur]) | unique) as $v
                     | .step = {values: [$v[] | {shown: (if . == 0 then "off" | tr else "\(.)/s" end), sent: tostring}], at: ($v | index($cur)), set: {name: "keyboard_repeat_rate", arguments: {}}, key: "value", words: ["slower", "faster"], number: true, kind: "amount"} | .row_kind = "amount"
                   elif $s == "keyboard" and .id == "keyboard:row:caps-lock" then
                     (["caps", "control", "escape"]) as $v
                     | .step = {values: [{shown: "caps lock", sent: "caps"}, {shown: "ctrl", sent: "control"}, {shown: "esc", sent: "escape"}], at: (($v | index($input.KEY_CAPS)) // 0),
                                set: {name: "keyboard_caps", arguments: {}}, key: "key", words: ["back", "next"], kind: "pick"} | .row_kind = "choice"
                   elif $s == "keyboard" and .id == "keyboard:row:compose-key" then
                     (["none", "ralt", "menu", "rwin"]) as $v
                     | .step = {values: [{shown: "none", sent: "none"}, {shown: "right alt", sent: "ralt"}, {shown: "menu", sent: "menu"}, {shown: "right super", sent: "rwin"}], at: (($v | index($input.KEY_COMPOSE)) // 0),
                                set: {name: "keyboard_compose", arguments: {}}, key: "key", words: ["back", "next"], kind: "pick"} | .row_kind = "choice"
                   elif $s == "keyboard" and .id == "keyboard:row:layout" then   # every layout here, yours first; one not yours is added as it is picked, one of yours removed among its steps
                     .step = {values: $layouts.values, at: $layouts.at, set: {name: "keyboard_use", arguments: {}}, key: "layout", kind: "pick"} | .row_kind = "choice" | .columns = []
                   else . end)
                # the minimized windows on the bar take its height and its length and draw no band: their sizes and band do
                # nothing there (the want of winpad), muted, each keeping its control; the reason is its sentence
                | (if $s == "bar" and $pad.place == "bar" and (.id | test("^bar:row:pad-(width|side|height|band)$"))
                       then .muted = true | .line = ("minimized windows are on the bar" | tr) else . end)
                | (if $s == "home" and $home.spark == "" and (.id | test("^home:row:(semantic|attach|model)$"))
                       then .switch = null | .row_kind = "fact" | .muted = true | .tool = null | .columns = [("needs spark" | tr)] else . end))   # what needs spark, where spark is not: a fact that says so (a muted fact, drawn as every fact), no switch, so its tool is not in the list
            # the minimized windows: one row on the bar page, their place its value, that opens their own page of six rows
            | (if $s == "bar" and $sub == "pad" then .rows |= map(select(.id | startswith("bar:row:pad-")) | .group = null) | .short = [.rows[].id] | .title = ("minimized windows" | tr)
               elif $s == "bar" and any(.rows[]; .id == "bar:row:pad-place") then
                 (.rows[] | select(.id == "bar:row:pad-place") | .step | .values[.at].shown | tr) as $at
                 | ([.rows[].id] | index("bar:row:pad-place")) as $i
                 | .rows |= (.[:$i] + [{id: "bar:row:pad", sign: "blank", text: "minimized windows", tool: null, more: [], columns: [$at],
                                        children: "spark-shell://bar/rows/pad", group: null, choice: true, row_kind: "choice"}] + [.[$i:][] | select(.id | startswith("bar:row:pad-") | not)])
                 | .short |= (map(if startswith("bar:row:pad-") then "bar:row:pad" else . end) | reduce .[] as $x ([]; if index([$x]) then . else . + [$x] end))
               else . end)
            | (if $s == "theme" then .look_back = {name: "theme_preview", arguments: {name: "off"}}
                 | .rows += [{id:"theme:gallery:open", text:"the gallery", sign:"opens", row_kind:"goes", columns:[.state],   # a link: its value muted (group five)
                              children:"spark-shell://theme/rows/gallery", chip:($chips[.state] // [])}]
               else . end)
            | .rows |= map(
                if $s == "theme" and (.tool.name // "") == "theme_save" then .tool.ask = ["name"]
                elif $s == "theme" and .id == "theme:picture" then .children = "spark-shell://files/rows" | .pick = {tool: "theme_picture", types: ($types | split(" "))}
                elif $s == "theme" and .id == "theme:wallpaper" then .children = "spark-shell://theme/rows/wallpapers" | .tool = null
                elif $s == "theme" and .id == "theme:row:dialog-motion" then .children = "spark-shell://theme/rows/animations" | .tool = null | .columns = [$anim] | .choice = true | .row_kind = "choice"
                elif $s == "theme" and .id == "theme:row:pointer" then .children = "spark-shell://theme/rows/pointers" | .tool = null | .columns = [$pointer] | .choice = true | .row_kind = "choice"
                elif ($s == "wired" or $s == "wifi") and (.id | startswith($s + ":network-settings")) then .sign = "opens" | .children = ("spark-shell://" + $s + "/rows/network/" + (.id | split(":network-settings ")[1])) | .more = []   # its page holds the settings: the row only opens it
                elif $s == "window" and (.tool.name // "") == "window_capture" then .key = ($desktopkeys["desktop.desktop-capture-" + .tool.arguments.what] // null)
                elif (.tool.name // "") == "layout_save" then .tool.ask = ["name"]
                elif (.tool.name // "") == "layout_rename" then .tool.ask = ["to"]
                elif $s == "layout" and .group == "recent" then .more = [{name: "layout_rename", arguments: {name: .tool.arguments.name}, ask: ["to"], said: "save as"}, {name: "layout_delete", arguments: {name: .tool.arguments.name}, said: "forget"}]
                elif $s == "layout" and (.tool.name // "") == "layout_open" then .more = [{name: "layout_rename", arguments: {name: .tool.arguments.name}, ask: ["to"], said: "rename"}, {name: "layout_delete", arguments: {name: .tool.arguments.name}, said: "remove"}]
                elif (.tool.name // "") == "time_date" then .tool.ask = ["date"]
                elif (.tool.name // "") == "time_time" then .tool.ask = ["time"]
                elif (.tool.name // "") == "storage_connect" and (.tool.arguments.address // "") == "" then .tool.ask = ["address", "user", "password"] | .tool.arguments = {}   # connect to server
                elif (.tool.name // "") == "storage_unlock" then .tool.ask = ["password"]   # the passphrase: the person types it, masked
                elif (.tool.name // "") == "reminders_add" then .tool.ask = ["words"]
                elif (.tool.name // "") == "wifi_hidden" then .tool.ask = ["name", "security", "password"]
                elif (.tool.name // "") == "wifi_connect" and (.tool.arguments.name as $n | $asks | index([$n])) then .tool.ask = ["password"]
                else . end)
            | .rows |= map(if $s == "power" then   # a key for each step (v0.182): the desktop keys for lock and log out, F11 and F12 for restart and shut down
                ({power_lock: $desktopkeys["desktop.desktop-lock"], power_logout: $desktopkeys["desktop.exit"], power_restart: "F11", power_shutdown: "F12"}[.tool.name // ""] // null) as $k
                | if $k == null then . else .key = $k end
                # no headings: lock and log out, air, then suspend, restart and shut down (group four); what a step closes is its sentence
                | .group |= (if . == "session" then null elif . == "system" then "" else . end)
                | if (.tool.name // "") | test("^power_(logout|restart|shutdown)$") then .line = (.columns[0] // null) | .columns = [] else . end
              elif $s == "reminders" and (.tool.name // "") == "reminders_add" then .key = "F7"   # the calendar: its new things carry their keys on their rows (group six)
              elif $s == "clock" and .id == "clock:row:timer-new" then .key = "F5"
              elif $s == "clock" and .id == "clock:row:timer-stopwatch" then .key = "F6"
              elif $s == "reminders" and (.tool.name // "") == "reminders_done" then .tool.said = "mark done"
              else . end)
            | .rows |= map(({"home:row:app-spacing": ["DIALOG_SPACING", "home_spacing", "to"], "theme:row:dialog-motion": ["DIALOG_ANIMATION", "theme_animation", "to"], "theme:row:text-size": ["TEXT_SIZE", "theme_text", "size"], "theme:row:transparency": ["ALPHA", "theme_transparency", "amount"]}[.id]) as $o
                | if $o != null and (($own | split(" ") | index($o[0])) != null) then .more = ((.more // []) + [{name: $o[1], arguments: {($o[2]): "theme"}, said: "the theme\u0027s"}]) else . end)   # a setting made yours: the way back to the theme (#a5-cascade); the show rows, the font and the icon set hold it as a value
            | .rows |= map(if $s == "clock" and (.tool.name // "") == "timer_start" then .tool = (.tool + {arguments: {}, ask: ["length"]})   # the timers of the calendar (#a5-timer)
              elif $s == "clock" and (.tool.name // "") == "timer_pause" then . + {more: [{name: "timer_stop", arguments: .tool.arguments, said: "stop"}, {name: "timer_add", arguments: (.tool.arguments + {minutes: "1"}), said: "one minute more"}, {name: "timer_add", arguments: (.tool.arguments + {minutes: "5"}), said: "five minutes more"}]}
              elif $s == "clock" and (.tool.name // "") == "timer_again" then . + {more: [{name: "timer_stop", arguments: .tool.arguments, said: "done"}]}
              elif $s == "clock" and (.tool.name // "") == "stopwatch_run" then . + {more: [{name: "stopwatch_lap", arguments: {}, said: "new lap", key: "F7"}, {name: "stopwatch_clear", arguments: {}, said: "clear"}]}
              else . end)
            | .rows |= map((.tool // {}) as $t | ($t.name // "") as $n   # a setting the panel turns over by a verb is a switch on a page: its own name, and the verb for a search (also)
                | {notifications_do_not_disturb: "do not disturb", keyboard_osk: "show", keyboard_header: "header", power_battery_warning: "", power_battery_shutdown: "",
                   bluetooth_power: "bluetooth", wifi_power: "wi-fi", output_mute: "mute", output_unmute: "mute", microphone_mute: "mute", microphone_unmute: "mute"}[$n] as $w
                | if $w == null then . else
                    (if ($t.arguments | has("state"))
                     then {on: ($t.arguments.state == "off"), turn_on: ($t | .arguments.state = "on"), turn_off: ($t | .arguments.state = "off")}
                     else ($n | sub("_(un)?mute$"; "")) as $d | {on: ($n | endswith("_unmute")), turn_on: {name: ($d + "_mute"), arguments: {}}, turn_off: {name: ($d + "_unmute"), arguments: {}}} end) as $sw
                    | .also = .text | .text = (if $w == "" then .text else ($w | tr) end) | .switch = $sw | .row_kind = "switch" | .tool = null | .sign = "blank" | .columns = []
                    | ({power_battery_warning: "a notification at 15% and at 5%", power_battery_shutdown: "near empty, a minute to cancel, then shut down"}[$n]) as $ln
                    | (if $ln == null then . else .line = ($ln | tr) end)   # what it does, on the line above the keys (line 084)
                    | .id = ($s + ":switch:" + ($n | sub("^[^_]+_"; "") | ltrimstr("un")) + (if $t.arguments.adapter then ":" + $t.arguments.adapter else "" end)) end)
            | .rows |= map(if ($s == "output" or $s == "microphone" or $s == "language") and .switch == null then   # one of several: the check every list of choices has; a dot says a state (connected)
                (if .sign == "dot" then .sign = "check" elif .sign == "ring" and .tool then .sign = "blank" else . end) else . end)
            # sound: the devices first, then the volume as one amount, then mute, all under the heading of the section, which
            # each row keeps as its group (group two, 2026-12-24). The two steps of the volume keys stay in the panel, which
            # the model reads (ask.sh); the page shows the amount in their place
            | (if $s == "output" or $s == "microphone" then ($s | tr) as $g | .rows |= map(.group = $g) else . end)
            | (if ($s == "output" or $s == "microphone") and ($level | test("^[0-9]+$")) and any(.rows[]; (.tool.name // "") == ($s + "_adjust")) then
                ($level | tonumber) as $lv | ([range(0; 101; 5)] + [$lv] | unique) as $v
                | .rows |= ([.[] | select(.id != ($s + ":switch:mute") and (.tool.name // "") != ($s + "_adjust"))]
                    + [{id: ($s + ":row:volume"), sign: "blank", text: ("volume" | tr), tool: null, more: [], columns: [], group: ($s | tr), row_kind: "amount",
                              step: {values: [$v[] | {shown: "\(.)%", sent: tostring}], at: ($v | index($lv)), set: {name: ($s + "_volume"), arguments: {}}, key: "volume", words: ["quieter", "louder"], number: true, kind: "amount"}}]
                    + map(select(.id == ($s + ":switch:mute"))))
              else . end)
            # one pick from rows of one choice each (rule B 7): the device, the language. Each value the own tool of its row;
            # the one in use has none, as it is in use. Rows the panel gives no tool stay rows. The pick keeps the group its
            # rows stood under: a sound device is named by its group where two picks share a name (output, then device)
            | def one_pick($id; $text; f):
                [.rows[] | select(f)] as $p
                | if ($p | length) > 0 and ([$p[] | select(.sign == "check")] | length) == 1 and all($p[]; .sign == "check" or .tool != null) then
                    ([.rows[] | f] | index(true)) as $at
                    | {id: $id, sign: "blank", text: $text, tool: null, more: [], columns: [], children: null, group: $p[0].group, row_kind: "choice",
                       step: {values: [$p | to_entries[] | {shown: .value.text, sent: (.key | tostring)} + (if .value.tool then {tool: .value.tool} else {} end)],
                             at: ($p | map(.sign == "check") | index(true)), kind: "pick"}} as $one
                    | .rows |= (.[:$at] + [$one] + [.[$at:][] | select(f | not)])
                    | [$p[].id] as $ids | .short |= reduce (.[] | . as $i | if ($ids | index([$i])) then $id else $i end) as $x ([]; if index([$x]) then . else . + [$x] end)
                  else . end;
              if $s == "output" or $s == "microphone" then one_pick($s + ":row:device"; "device" | tr; .sign == "check" or (.tool.name // "") == ($s + "_use"))
              elif $s == "language" then one_pick("language:row:language"; "language"; (.tool.name // "") == "language_use")
              else . end
            # the place of the bar: one pick named by its group, each place a value with its own tool (bar_top, bar_off),
            # the one in use at the stop of the page; the panel keeps a line a place, which the model reads (B, 2026-12-23).
            # Its values go in English under the key place, which names no argument: the dialog says them in the language
            # with place as their context, so hidden can agree with the bar, apart from the hidden of a module (under to)
            | (if $s == "bar" and any(.rows[]; .group == "place") then
                [.rows[] | select(.group == "place")] as $p
                | .rows |= ([{id: "bar:row:place", sign: "blank", text: "place", tool: null, more: [], columns: [], children: null, group: "place", row_kind: "choice",
                              step: {values: [$p[] | (if .text == "hidden" then "off" else .text end) as $to | {shown: .text, sent: $to, tool: {name: ("bar_" + $to), arguments: {}}}],
                                     at: ($p | map(.sign == "check") | index(true) // 0), key: "place", kind: "pick"}}]
                    + map(select(.group != "place")))
                | [$p[].id] as $ids | .short |= reduce (.[] | . as $i | if ($ids | index([$i])) then "bar:row:place" else $i end) as $x ([]; if index([$x]) then . else . + [$x] end)
              else . end)
            # time & language (page-changes, 2026-12-24): the time zone, automatic time, the date and the time, the time format,
            # the first day of the week and the language, one level; the timers after them, apart. The time zone and the
            # language are picks; the date and the time stay in place, muted while automatic time is on
            | (if $s == "clock" then
                [.rows[] | select(.id | startswith("clock:row:timer-"))] as $timers
                | .rows |= ([.[] | select(.id == "clock:row:zone")
                      | .text = ("time zone" | tr) | .tool = null | .columns = [] | .row_kind = "choice"
                      | if ($zones.values | length) > 0 then .step = {values: $zones.values, at: $zones.at, set: {name: "time_zone", arguments: {}}, key: "zone", kind: "pick"}
                        else .columns = [$time.zone] | .muted = true | .line = ("no time zones on this computer" | tr) | del(.row_kind) end]
                    + [.[] | select(.id == "clock:row:auto")
                      | if (.tool.name // "") == "time_auto" then
                          .switch = {on: ($time.auto == "on"), turn_on: {name: "time_auto", arguments: {state: "on"}}, turn_off: {name: "time_auto", arguments: {state: "off"}}}
                          | .row_kind = "switch" | .tool = null | .columns = [] | .line = ("needs your password" | tr)
                        else .muted = true end]   # no time sync here: said, and the date and the time still set
                    + [.[] | select(.id == "clock:row:date" or .id == "clock:row:time") | if .tool == null then .muted = true else . end]
                    + [{id: "clock:row:format", sign: "blank", text: ("time format" | tr), tool: null, more: [], columns: [], group: null, row_kind: "choice",
                        step: {values: [{shown: ("12-hour" | tr), sent: "12"}, {shown: ("24-hour" | tr), sent: "24"}], at: (["12", "24"] | index($time.format) // 1),
                               set: {name: "time_format", arguments: {}}, key: "format", words: ["back", "next"], kind: "pick"}},
                       {id: "clock:row:week", sign: "blank", text: ("first day of week" | tr), tool: null, more: [], columns: [], group: null, row_kind: "choice",
                        step: {values: [{shown: ("sunday" | tr), sent: "sunday"}, {shown: ("monday" | tr), sent: "monday"}], at: (["sunday", "monday"] | index($time.week) // 0),
                               set: {name: "time_week", arguments: {}}, key: "day", words: ["back", "next"], kind: "pick"}}]
                    + (if ($langs | length) > 0 then [{id: "clock:row:language", sign: "blank", text: ("language" | tr), tool: null, more: [], columns: [], group: null, row_kind: "choice",
                        step: {values: [$langs[] | {shown: .shown, sent: .sent, tool: {name: "language_use", arguments: {language: .sent}}}], at: ([$langs[].now] | index(true) // 0), kind: "pick"}}] else [] end)
                    + $timers)
                | .short = [.rows[].id] else . end)
            # a row that only says something names its kind. A fault is something the page needs that should work here and
            # does not (no keyring, no audio system, a read that failed): row:fault, in full ink over its reason, row:why.
            # A state is an empty list, a choice or a limit of this machine (nothing playing, no battery, a VPN where no
            # NetworkManager runs): row:none, muted, with its reason or the way to set it up.
            | .rows |= map(if .id == $s + ":row:none" then .muted = true else . end)
            # a fact on the network pages (a link speed, a radio off by its hardware switch, a service stopped): its name
            # full and its value muted, as time & language says one (the UI/UX manager, 2026-12-25)
            | (if ($s == "wifi" or $s == "bluetooth" or $s == "wired") then .rows |= map(if .tool == null and .step == null and .switch == null
                and .children == null and ((.more // []) | length == 0) and .page == null and .signal == null
                and ([.columns[]? | strings | select(. != "")] | length > 0) then .muted = true | .row_kind = "fact" else . end) else . end)
            # find new devices stands apart from the devices: a group with no name is air before it
            | (if $s == "bluetooth" then .rows |= map(if .id == "bluetooth:scan" then .group = "" else . end) else . end)
            # and join a hidden network from the networks, with the ip address after it (the designer, 2026-12-25)
            | (if $s == "wifi" then .rows |= map(if (.tool.name // "") == "wifi_hidden" or (.id | startswith("wifi:network-settings")) then .group = "" else . end) else . end)
            | .rows |= map(if $s == "scanners" and (.id | startswith("scanners:row:scanner-")) then .children = ("spark-shell://scanners/rows/scanner/" + (.id | ltrimstr("scanners:row:scanner-"))) | .sign = "opens" else . end)   # a scanner opens its page (group four)
            | .rows |= map(if $s != "notifications" then .   # a history row: its app at the end of the row; clear all with nothing on the screen, dimmed in place (group four)
                elif (.tool.name // "") == "notifications_restore" then .end = true
                elif .id == "notifications:row:clear-all" and .tool == null then .muted = true | .row_kind = "does" else . end)   # an action dimmed in place, no note apart

            # a tick is never part of a name: a saved network says so in its summary, and where it is out of reach (line 155)
            | (if $s == "wifi" then (" " + $tick + " saved") as $sv | .rows |= map(if (.text | contains($sv)) then
                .text = (.text | split($sv) | join("")) | .columns = [(if (.columns | index("not in reach")) then "saved, out of range" | tr else ("network|saved" | tr | if . == "network|saved" then "saved" else . end) end)] else . end) else . end)
            | .rows |= map(if $s == "notes" and (.tool.name // "") == "notes_open" then .tool.said = "edit" else . end)
            | .rows |= map(if (.tool.name // "") == "wifi_setup" then .tool.said = "set up" else . end)
            | .rows |= map(if .id == "scanners:row:add" then .children = "spark-shell://printers/rows/add" | .sign = "opens" | .group = "" else . end)   # add a device: printing'"'"'s add page, after a gap
            | .rows |= map(if .id == "scanners:row:setup" then .tool = {name: "printers_setup", arguments: {}, said: "set up"} | .row_kind = "does" else . end)' | provide_rows_more "$1" | provide_rows_place "$1" && _prs=0 || _prs=$?
    PANEL_FACTS=''; THEME_ENUM_NOW=''; WIFI_TOOL_READ=''; WIN_FACTS_READ=''   # the next read sees a palette saved, a manager started meanwhile
    read_once_end; ROWS_READ=''   # and a device plugged in meanwhile
    return "$_prs"
}
provide_rows_place() { case $1 in theme) appearance_sections ;; window) provide_rows_window ;; layout) provide_rows_layout ;; *) cat ;; esac; }   # stdin: a rows resource -> the same as the workspace place shows it
provide_rows_window() {   # stdin: the window section's rows -> the same with the workspace facts in; no sway: no rows
    screens_json | jq -c 'if type == "array" then . else [] end' > "$TMP/win.screens" 2>/dev/null || echo '[]' > "$TMP/win.screens"   # the screens' models, for the headings
    jq -c --slurpfile T "$(lang_json)" --slurpfile facts "$TMP/win.facts" --slurpfile screens "$TMP/win.screens" --arg sep "$PANEL_SEP" --arg w_none "$(tl 'no windows')" --arg w_one "$(tl '1 window')" --arg w_many "$(tl '%s windows')" --arg w_nodesk "$(tl 'no desktop')" --argjson left "$(win_left_map)" --arg forced "$(cat "$(system_kept end.left.name)" 2>/dev/null)" '
        def tr: ($T[0][.] // .);
        def step($n; $a; $w): {name: $n, arguments: $a, said: $w};
        def outs: $screens[0] // [] | map(select(type == "object" and (.name | type) == "string"));
        '"$SCREEN_CALLED_JQ"'
        def screened: . as $g | if ($g | type) != "string" then $g else (first(outs[] | {key: " \($sep) \(.name)", value: " \($sep) \(called)"} | select(.key as $k | $g | endswith($k))) // null) as $s
            | if $s == null then $g else $g[0:($g | length) - ($s.key | length)] + $s.value end end;   # a screen by its model, as the display place shows it; the port where two share one or it has none (v0.162.1)
        ($facts[0] // null) as $f
        | if $f.here == null then .state = $w_nodesk | .rows = []
          else (($f.windows | map({key: (.id | tostring), value: .})) | from_entries) as $by
            | ($f.windows | length) as $n
            | .state = (if $n == 0 then $w_none elif $n == 1 then $w_one else ($w_many | sub("%s"; ($n | tostring))) end)
            | ([.rows[] | select(.tool.name == "window_capture" and .tool.arguments.what == "window") | .key // empty][0] // null) as $capkey
            | ([.rows[] | select(.tool.name == "window_focus") | . as $r | $r.tool.arguments.name as $id | $by[$id] as $w | select($w != null)
                | $r + {group: ($w.group | screened), ws: $w.ws, front: $w.front,
                    tool: ($r.tool + {said: "put in front"}),   # its workspace and placement are picks on its page (group five)
                    more: ([step("window_view"; {name: $id}; "view") + {children: ("spark-shell://window/rows/window/" + $id)},
                           step("window_capture"; {what: "window", name: $id}; "capture this window") + (if $capkey == null then {} else {key: $capkey} end),
                           step("window_close"; {name: $id}; "close")]
                          + (($left[$id] // "") as $prog | if $prog != "" then [step("window_end"; {name: $id}; ("end %s" | tr | sub("%s"; $prog)))]
                                + (if $forced == $prog then [step("window_force"; {name: $id}; ("force %s" | tr | sub("%s"; $prog)))] else [] end) else [] end))}]
               + (if ($f.here.empty // false) then [{id: "window:none", sign: "blank", text: ("no windows here" | tr), tool: null, more: [], columns: [], children: null, group: ($f.here.group | screened), muted: true, ws: $f.here.ws}] else [] end)
               | sort_by([.ws < 0, .ws]) | map(del(.ws))) as $wins
            | ([.rows[] | select(.tool.name == "window_capture" and .tool.arguments.what != "window")]) as $caps
            | ($f.here.arrange // "split") as $a
            | .rows = $wins + [{id: "window:arrange", sign: "opens", text: ("arrange windows" | tr), tool: null, more: [], choice: true, row_kind: "choice",
                columns: [if $a == "split" then "side by side" else $a end], children: "spark-shell://window/rows/arrange", group: ""}] + ($caps | map(.group = ""))
          end'
}
provide_window_rows() {   # provide_window_rows URI -> a picker as a rows resource: arrange, move/ID or place/ID
    win_facts > "$TMP/win.facts"
    _pwk=$(python3 -I "$REPO/lib/home.py" map "$(wm_config_template)")
    family_set "$(bar_style GLYPH_FAMILY stone)"
    _pwm=$(for _n in 1 2 3 4 5 6 7 8 9 10; do bar_ws_label "$_n"; echo; done | jq -R . | jq -cs .)   # the bar's labels, one a line
    screens_json | jq -c 'if type == "array" then . else [] end' > "$TMP/win.screens" 2>/dev/null || echo '[]' > "$TMP/win.screens"   # a window's screen by its model (group five)
    jq -cn --slurpfile T "$(lang_json)" --slurpfile screens "$TMP/win.screens" --slurpfile facts "$TMP/win.facts" --argjson keys "$_pwk" --argjson marks "$_pwm" --argjson places "${BAR_WORKSPACES:-5}" --arg uri "${1#spark-shell://window/rows/}" '
        def outs: $screens[0] // [] | map(select(type == "object" and (.name | type) == "string"));
        '"$SCREEN_CALLED_JQ"'
        def pick($id; $text; $on; $tool; $key; $group): {id: $id, sign: (if $on then "check" else "blank" end), text: $text, tool: (if $on then null else $tool end), more: [], columns: [], children: null, group: $group, back: true}
            + (if $key == null then {} else {key: $key} end);
        ($facts[0] // {windows: [], spaces: []}) as $f
        | ($uri | split("/")) as $u
        | ($f.windows | map(select((.id | tostring) == ($u[1] // ""))) | first) as $w
        | ($w.label // "" | split(": ")[0]) as $app
        | if $u[0] == "arrange" then ($f.here.arrange // "split") as $a
            | {title: "arrange windows", rows: [
                pick("window:arrange:split"; "side by side"; $a == "split"; {name: "window_split", arguments: {}}; $keys["layout.toggle-split"]; "arrange windows"),
                pick("window:arrange:tabs"; "tabs"; $a == "tabs"; {name: "window_tabs", arguments: {}}; $keys["layout.tabs"]; "arrange windows"),
                pick("window:arrange:stacked"; "stacked"; $a == "stacked"; {name: "window_stacked", arguments: {}}; $keys["layout.stack"]; "arrange windows"),
                {id: "window:arrange:note", sign: "blank", text: "this workspace now, and every new workspace", tool: null, more: [], columns: [], children: null, group: null, muted: true}]}
          elif $w == null then {title: "that window", rows: [{id: "window:gone", sign: "blank", text: "that window is no longer open", tool: null, more: [], columns: [], children: null, group: null, muted: true}]}
          elif $u[0] == "window" then ($w.id | tostring) as $id   # the page of a window (group five): its picks, its facts, its actions
            | ([range(1; $places + 1)] + [$f.spaces[].num | select(. >= 1 and . <= 99 and floor == .)] | unique) as $nums
            | ($nums | index([$w.ws])) as $at
            | ([{h: "tiled", t: "tiled"}, {h: "floating", t: "floating"}, {h: "full", t: "full screen"}, {h: "left", t: "left half"}, {h: "right", t: "right half"},
                {h: "up", t: "top half"}, {h: "down", t: "bottom half"}, {h: "min", t: "minimized"}]) as $how
            | {title: ($w.app // $app), state: ($w.title // ""), rows: [
                {id: "window:page:front", sign: "blank", text: "put in front", tool: {name: "window_focus", arguments: {name: $id}, said: "put in front"}, more: [], columns: [], children: null, group: null},
                {id: "window:page:workspace", sign: "blank", text: "workspace", tool: null, more: [], columns: [], children: null, group: null, row_kind: "choice",
                 step: {values: [$nums[] | . as $n | (first($f.spaces[] | select(.num == $n)) // {}) as $s
                     | {shown: (if ($s.label // "") != "" then $s.label else ($n | tostring) end), sent: ($n | tostring)}
                     + (if $s.screen != null and ([$f.spaces[].screen] | unique | length) > 1
                        then {columns: [first(outs[] | select(.name == $s.screen) | called) // $s.screen]} else {} end)],
                     at: ($at // ($nums | length)), none: ($w.place // ""), set: {name: "window_move", arguments: {name: $id}}, key: "to", words: ["back", "next"], kind: "pick"}},
                {id: "window:page:placement", sign: "blank", text: "placement", tool: null, more: [], columns: [], children: null, group: null, row_kind: "choice",
                 step: {values: [$how[] | {shown: .t, sent: .h}], at: ([$how[].t] | index([$w.placed]) // 0), set: {name: "window_place", arguments: {name: $id}}, key: "how", words: ["back", "next"], kind: "pick"}},
                {id: "window:page:screen", sign: "blank", text: "screen", tool: null, more: [], columns: [($w.screen // "") as $o | (first(outs[] | select(.name == $o) | called) // $o)], children: null, group: null, muted: true, row_kind: "fact"},
                {id: "window:page:size", sign: "blank", text: "size", tool: null, more: [], columns: [$w.size // ""], children: null, group: null, muted: true, row_kind: "fact"},
                {id: "window:page:capture", sign: "blank", text: "capture this window", tool: {name: "window_capture", arguments: {what: "window", name: $id}, said: "capture this window"}, more: [], columns: [], children: null, group: null}
                + (if $keys["desktop.desktop-capture-window"] then {key: $keys["desktop.desktop-capture-window"]} else {} end),
                {id: "window:page:close", sign: "blank", text: "close", tool: {name: "window_close", arguments: {name: $id}, said: "close"}, more: [], columns: [], children: null, group: null}]}
            | .rows |= map(.text |= tr)   # its rows in the language, as the workspaces rows are (group five)
          elif $u[0] == "move" then ($w.ws) as $at
            | ($f.spaces | map({key: (.num | tostring), value: .}) | from_entries) as $by
            | {title: $app, rows: [(([range(1; $places + 1)] + [$f.spaces[].num]) | unique)[] | . as $n | ($by[$n | tostring] // {mark: (($marks[$n - 1] // "") | if . == ($n | tostring) then "" else . end), apps: []}) as $s
                | pick("window:move:\($n)"; (($n | tostring) + (if ($s.mark // "") != "" then " " + $s.mark else "" end)); $n == $at;
                    {name: "window_move", arguments: {name: ($w.id | tostring), to: ($n | tostring)}}; null; "move to workspace")
                  + {columns: [if ($s.apps | length) > 0 then ($s.apps | join(", ")) else "empty" end]}]}
          elif $u[0] == "place" then ($w.id | tostring) as $id
            | def how($h; $text; $on; $key): pick("window:place:" + $h; $text; $on; {name: "window_place", arguments: {name: $id, how: $h}}; $keys[$key]; "placement");
              {title: $app, rows: [
                how("tiled"; "tiled"; $w.placed == "tiled"; "desktop.desktop-window-float"),
                how("floating"; "floating"; $w.placed == "floating"; "desktop.desktop-window-float"),
                how("full"; "full screen"; $w.placed == "full screen"; "window.fullscreen"),
                how("left"; "left half"; false; "desktop.desktop-window-left"),
                how("right"; "right half"; false; "desktop.desktop-window-right"),
                how("up"; "top half"; false; "desktop.desktop-window-up"),
                how("down"; "bottom half"; false; "desktop.desktop-window-down")]}
          else {title: "", rows: []} end'
}
provide_layout_page() {   # provide_layout_page NAME -> a saved layout's page (group five): open, what it puts in front and beside, rename, remove
    case $1 in ''|.*|*/*) return 1 ;; esac
    [ -f "$LAYOUTS_DIR/$1" ] || return 1
    jq -c --slurpfile T "$(lang_json)" --arg n "$1" --arg label "$(layout_label "$LAYOUTS_DIR/$1")" '
        def tr: ($T[0][.] // .);
        def row: {sign: "blank", tool: null, more: [], columns: [], children: null, group: null} + . | .text |= tr;
        {title: $label, state: (.why // "" | gsub("[\n\r]"; " ")), rows: ([
            {id: "layout:page:open", text: "open", tool: {name: "layout_open", arguments: {name: $n}, said: "open"}},
            {id: "layout:page:front", text: "in front", columns: [.main.app // ""], muted: true, row_kind: "fact"},
            (if ((.side // []) | length) > 0 then {id: "layout:page:beside", text: "beside", columns: [[.side[] | .app // empty] | join(", ")], muted: true, row_kind: "fact"} else empty end),
            {id: "layout:page:rename", text: "rename", tool: {name: "layout_rename", arguments: {name: $n}, ask: ["to"], said: "rename"}},
            {id: "layout:page:remove", text: "remove", tool: {name: "layout_delete", arguments: {name: $n}, said: "remove"}}] | map(row))}
        | .short = [.rows[].id]' "$LAYOUTS_DIR/$1"
}
layout_meta() {   # -> {NAME: {apps, why}}, a layout saved or kept for the history; the saved one wins
    for _lmf in "$KEPT_LAYOUTS"/* "$LAYOUTS_DIR"/*; do
        [ -f "$_lmf" ] || continue
        jq -c --arg n "${_lmf##*/}" '{($n): {apps: (([.main.app] + [(.side // [])[] | .app]) | map(select(. != null)) | join(", ")), why: (.why // "" | gsub("[\\n\\r]"; " "))}}' "$_lmf" 2>/dev/null
    done | jq -cs 'add // {}'
}
provide_rows_layout() {   # stdin: the layout section's rows -> the same with each layout's apps and why
    _prl=''; [ ! -f "$LAYOUT_LAST" ] || _prl=$(layout_words "$LAYOUT_LAST")
    jq -c --slurpfile T "$(lang_json)" --slurpfile facts "$TMP/win.facts" --argjson meta "$(layout_meta)" --arg sep "$PANEL_SEP" --arg last "$_prl" '
        def tr: ($T[0][.] // .);
        ($facts[0] // null) as $f | ($f.here != null) as $desk
        | .rows |= ([.[] | (.tool.name // "") as $t
            | if $t == "layout_open" then
                ($meta[.tool.arguments.name] // {apps: "", why: ""}) as $m
                | (if .group == "recent" then ([$m.apps, (.columns[0] // "")] | map(select(. != "")) | join(", ")) else $m.apps end) as $c
                | .columns = (if $c == "" then [] else [$c] end)
                | .wide = ([$c, $m.why] | map(select(. != "")))
                | .line = (([.text, $m.apps, $m.why] + (if $desk then [] else ["in a terminal" | tr] end)) | map(select(. != "")) | join(" \($sep) "))
                | .tool.said = "open"
                | if .group == "recent" then . else .more = [{name: "layout_view", arguments: {}, said: "view", children: ("spark-shell://layout/rows/layout/" + (.tool.arguments.name | @base64 | gsub("="; "") | gsub("[+]"; "-") | gsub("/"; "_")))}] + (.more // []) end   # a saved one: its page (group five)
              elif $t == "layout_add" then .text = .tool.arguments.name | .group = "also open" | .columns = (if $last == "" then [] else ["suggested for " + $last] end)
              elif $t == "layout_save" and ($f.here.empty != false) then .tool = null | .muted = true
              elif .id == "layout:row:none-saved" then   # on the desktop save as a layout is the row under it: no note (group five)
                if $desk then empty else .text = ("none saved" | tr) | .group = "layouts" | .muted = true end
              else . end]
          | map(select(.group == "also open")) + map(select(.group != "also open")))'
}
provide_rows_more() {   # provide_rows_more SECTION -- stdin: a rows resource -> the same with one row a thing, its other steps in more, and its page
    jq -c --arg s "$1" --argjson page "$([ "${PANEL_FACTS:-}" = 1 ] && echo true || echo false)" '
        def step($n; $a; $w): {name: $n, arguments: $a, said: $w};
        def b64: @base64 | gsub("="; "") | gsub("[+]"; "-") | gsub("/"; "_");
        ([.rows[] | select(.tool.name == "wifi_connect" or .tool.name == "wifi_disconnect") | .tool.arguments.name]) as $around
        | ([.rows[] | select(.tool.name == "wifi_forget") | .tool.arguments.name]) as $saved
        | ([.rows[] | select(.tool.name == "bluetooth_forget") | .tool.arguments.name]) as $paired
        | ([.rows[] | select(.tool.name == "storage_unmount") | .tool.arguments.name]) as $mounted
        | ([.rows[] | select(.tool.name == "storage_eject") | {key: .group, value: .tool.arguments}] | from_entries) as $drives
        | ([.rows[] | select(.tool.name == "storage_lock" and $page) | {key: .text, value: .tool.arguments}] | from_entries) as $locks
        | ([.rows[] | select((.group // "") as $g | $g != "" and ($drives | has($g)) and (.tool == null or ((.tool.name // "") | test("^storage_(open|mount|unlock)$")))) | .tool.arguments.name // empty]) as $hosts
        | ([.rows[] | select((.tool.name // "") | test("^storage_(disconnect|forget|login)$")) | {a: .tool.arguments.address, s: step(.tool.name; .tool.arguments;
             (if .tool.name == "storage_login" then (if .tool.arguments.state == "on" then "connect at login" else "stop connecting at login" end) else (.tool.name | ltrimstr("storage_")) end))}]) as $shares
        | .rows |= map(
            (.tool.name // "") as $t | (.tool.arguments.name // "") as $n | (.group // "") as $g
            | if $s == "wifi" and $t == "wifi_forget" then
                (if ($around | index([$n])) then empty
                 else {id: ("wifi:saved " + $n), sign: "blank", text: (.text | sub("^forget "; "")), tool: null, more: [step("wifi_forget"; {name: $n}; "forget")], columns: ["saved, out of range"], children: null, group: null} end)
              elif $s == "wifi" and ($t == "wifi_connect" or $t == "wifi_disconnect") and ($saved | index([$n])) then .more += [step("wifi_forget"; {name: $n}; "forget")]
              elif $s == "bluetooth" and $t == "bluetooth_forget" then empty
              elif $s == "bluetooth" and ($t == "bluetooth_connect" or $t == "bluetooth_disconnect") and ($paired | index([$n])) then .more += [step("bluetooth_forget"; {name: $n}; "forget")]
              elif $s == "storage" and ($t == "storage_unmount" or $t == "storage_eject") then empty
              elif $s == "storage" and $page and $t == "storage_lock" then
                  (.text as $tx | if ($hosts | index([$tx])) then empty   # the volume it opened takes lock among its actions
                   else .tool as $lk | .tool = null | .more = [step("storage_lock"; $lk.arguments; "lock")] + (if $drives | has($g) then [step("storage_eject"; $drives[$g]; "eject")] else [] end) end)   # none listed: its own row keeps lock and eject
              elif $s == "storage" and ($t | test("^storage_(disconnect|forget|login)$")) then empty
              elif $s == "storage" and ($t == "storage_open" or $t == "storage_connect") and ((.tool.arguments.name // .tool.arguments.address // "") | test("^(smb|nfs)://")) then
                  (.tool.arguments.name // .tool.arguments.address) as $na
                  | if $page then .more += [{name: "storage_view", arguments: {}, said: "view", children: ("spark-shell://storage/rows/drive/" + ($na | b64))}] + [$shares[] | select(.a == $na) | .s] | .network = true   # its page holds the rest (group four)
                    else .more += [$shares[] | select(.a == $na) | .s] end
              elif $s == "storage" and $g != "" and ($drives | has($g)) and ($t == "storage_open" or $t == "storage_mount" or $t == "storage_unlock" or .tool == null) then
                  .more += ((if $t == "storage_open" and ($mounted | index([$n])) and ($page | not) then [step("storage_unmount"; {name: $n}; "unmount")] else [] end)
                      + (if $locks | has($n) then [step("storage_lock"; $locks[$n]; "lock")] else [] end) + [step("storage_eject"; $drives[$g]; "eject")])
              else . end)
        | .rows |= map(if $s == "storage" and (.tool.name // "") == "storage_unlock" then .row_kind = "does" else . end)   # unlock is a step: its value muted as a step value is; it asks a password in its form
        | .rows |= map(
            if ($s == "apps" and .tool.name == "apps_open") or ($s == "reminders" and .date != null)
               or ($s == "wifi" and (.tool.name == "wifi_connect" or .tool.name == "wifi_disconnect" or (.id | startswith("wifi:saved "))))
               or ($s == "bluetooth" and ((.tool.name // "") | test("^bluetooth_(connect|disconnect|pair)$"))) or ($s == "storage" and (((.tool.name // "") | test("^storage_(open|mount)$")) or (.tool.name == "storage_connect" and (.tool.arguments.address // "") != "")))
            then (if .network then . else .page = ("spark-shell://" + $s + "/page/" + (.id | b64)) end) else . end | del(.network))
        # home page of storage (group four): a drive of one volume has no heading, its volume stands alone; the system
        # disk opens disk usage
        | if $s == "storage" and $page then
            ([.rows[] | .group // empty] | group_by(.) | map({key: .[0], value: length}) | from_entries) as $count
            | .rows |= map(if (.group // "") != "" and .group != "network drives" and $count[.group] == 1 then .group = null else . end
                | if .id == "storage:row:system-disk" then .children = "spark-shell://system/rows/space" else . end)
          else . end'
}
provide_wall_rows() {   # -> the wallpaper list as a rows resource: the drawings with a preview each, a picture of yours, a color, the ground
    _tp=$(thumb_palette)
    provide_wall_thumbs   # the previews drawn apart; a row without one yet draws none, and the host reads the list again once they are made
    _gr=$(wall_ground); _cc=''; ! wall_color || _cc=$(wall_hex "$WALLPAPER")
    echo '[]' > "$TMP/wall.screens"; [ "$OS" = Darwin ] || appearance_screens > "$TMP/wall.screens" 2>/dev/null || echo '[]' > "$TMP/wall.screens"   # the screens and the loops, after this theme
    [ -s "$TMP/wall.screens" ] || echo '[]' > "$TMP/wall.screens"
    panel_rows wallpapers full | rows_plain | while IFS="$TAB" read -r _m _t _a _x; do provide_row_line theme "$_m" "$_t" "$_a" "$_x"; done \
        | jq -Rn --arg types "$WALL_MEDIA_TYPES" --arg dir "$THUMB_DIR" --arg tp "$_tp" --arg ground "$_gr" --arg color "$_cc" --arg theme "${THEME:-}" --slurpfile screens "$TMP/wall.screens" '
            [inputs | split("\u001f") | {id: .[0], sign: .[1], text: .[2], tool: (if .[3] == "" then null else {name: .[3], arguments: (.[4] | fromjson)} end), more: [],
                columns: ((.[5] // "") | split("|") | .[1:2] | map(select(. != ""))), children: null, group: ((.[5] // "") | split("|") | .[0] | if . == "" or . == null then null else . end)}
             | if .group == "illustrations" then .preview = ($dir + "/" + .text + "-" + $tp + "-960.png") elif .group == "this theme" then .preview = ($dir + "/" + $theme + "-" + .text + "-960.png") else . end   # the names wall_thumbs gives them
             | if .id == "theme:wallpaper default" then .chip = [$ground] elif .id == ("theme:show:" + .text) and .group == "yours" and $color != "" and .columns == ["a color"] then .chip = [$color] else . end
             | if .id == "theme:wallpaper-color" then .tool.ask = ["color"] | .swatch = (if $color != "" then $color else $ground end) else . end   # the color the picker opens on: the one in use, else the ground
             | if (.tool.name // "") == "theme_wallpaper" then .quiet = true else . end   # a drawing or the ground kept in place, nothing said
             | if .id == "theme:wallpaper-picture" then .children = "spark-shell://files/rows" | .pick = {tool: "theme_wallpaper_picture", types: ($types | split(" "))} else . end]
            | {title: "wallpaper", state: "", rows: ([.[] | select(.group == "this theme")] + ($screens[0] // []) + [.[] | select(.group != "this theme")]), short: []}'
}
provide_wall_thumbs() {   # cache makers outlive a read; only the provider's owned watcher sends notifications
    [ -z "$(find "$THUMB_DIR/.making" -mmin +5 2>/dev/null)" ] || lock_drop "$THUMB_DIR/.making"   # a maker that died left its lock
    ( provide_close_authority; exec 8>&-
      mkdir_state "$THUMB_DIR" && lock_take "$THUMB_DIR/.making" || exit 0
      TMP=$(mktemp -d) || { lock_drop "$THUMB_DIR/.making"; exit 0; }   # never use the provider's scratch, lock or pipe
      trap 'lock_drop "$THUMB_DIR/.making"; rm -rf "$TMP"' EXIT; trap 'exit 143' INT TERM HUP
      WALL_THUMB_SAID=provide_thumb_said; wall_thumbs
      _pwm=0; [ ! -f "$TMP/thumbs.made" ] || read -r _pwm < "$TMP/thumbs.made" || :
      _pws=0; [ ! -f "$TMP/thumbs.said" ] || read -r _pws < "$TMP/thumbs.said" || :
      [ "$_pwm" = "$_pws" ] || provide_thumb_mark "$_pwm"
    ) >/dev/null 2>&1 </dev/null 3>&- 4<&- 5>&- &
}
provide_thumb_said() {   # provide_thumb_said COUNT -- the host told at the first picture made and at each sixth after it: the list fills as they come, never all at the end
    case $1 in 1|7|13|19|25|31|37|43|49) provide_thumb_mark "$1"; echo "$1" > "$TMP/thumbs.said" ;; esac
}
provide_thumb_mark() (   # generated cache data: replace the entry, never follow or copy an old marker
    [ ! -d "$THUMB_DIR/.revision" ] || return 1
    _thumb_stage=$(mktemp "$THUMB_DIR/.revision.XXXXXX") || return 1
    trap 'rm -f "$_thumb_stage"' EXIT; trap 'exit 143' INT TERM HUP
    printf '%s %s\n' "${TMP##*/}" "$1" > "$_thumb_stage" && mv -f "$_thumb_stage" "$THUMB_DIR/.revision"
)
provide_anim_rows() {   # -> the dialog's motion as a rows resource: the pieces and none, the one in use checked, each with its folder in the palette in use; then the theme's own opening and closing, each a reel picked from your files
    _ap=$(anim_palette); _an=$(anim_now); _apo=$(anim_for_palette "$_ap"); _anl="$ANIMATION_NAMES none"
    anim_drawn "$_ap" || _apo=''   # no shipped set for this palette: no piece is its own
    ! anim_folder own '' >/dev/null || _anl="own $_anl"   # a theme with its own opening and closing
    _ard=$(theme_dir "${THEME:-none}"); _aro=''; _arc=''
    [ -z "$_ard" ] || [ ! -f "$_ard/${_ard##*/}-dialog-open.webp" ] || _aro=1
    [ -z "$_ard" ] || [ ! -f "$_ard/${_ard##*/}-dialog-close.webp" ] || _arc=1
    _art=''; case ${THEME:-none} in none) ;; *) _art=1 ;; esac   # a theme in use takes a reel; with none there is no theme to hold one
    for _n in $_anl; do
        _af=''; [ "$_n" = none ] || _af=$(anim_folder "$_n" "$_ap") || _af=''
        printf '%s\t%s\n' "$_n" "$_af"
    done | jq -Rn --arg now "$_an" --arg paired "$_apo" --arg open "$_aro" --arg close "$_arc" --arg theme "$_art" '
        def reel($id; $text; $which; $set): {id: ("theme:motion:" + $id), group: "the theme'"'"'s own", text: $text, sign: "opens", tool: null, columns: [if $set != "" then "its own" elif $now == "none" then "no motion" else $now end],   # what plays, never none: a reel of its own, the piece in use, or no motion where the dialog has none
            children: "spark-shell://files/rows", pick: {tool: "theme_reel", types: ["webp"], arguments: {which: $which}},
            more: (if $set != "" then [{name: "theme_reel", arguments: {which: $which, path: "none"}, said: "take it away"}] else [] end)};
        [inputs | split("\t") | {id: ("theme:animation:" + .[0]), sign: (if .[0] == $now then "check" else "blank" end), text: .[0],
            tool: {name: "theme_animation", arguments: {to: .[0]}}, more: [], children: null, group: null, quiet: true,
            columns: (if .[0] == $paired then ["the palette'"'"'s own"] else [] end)}
          + (if .[1] != "" then {film: .[1]} else {} end)]
        + (if $theme != "" then [reel("open"; "opening"; "open"; $open), reel("close"; "closing"; "close"; $close)] else [] end)
        | {title: "home motion", state: "", rows: ., short: []}'
}
theme_chips() {   # theme_chips SECTION -> {NAME: [nine colors]}, {} for any other section
    [ "$1" = theme ] || { printf '{}'; return 0; }
    dirs_cached theme.chips "$(THEME_DIRS)" theme_chips_now
}
theme_chips_now() { theme_facts | jq -Rnc 'reduce (inputs | split("\t")) as $f ({}; .[$f[0]] = ($f[10:] | map(select(test("^#[0-9A-Fa-f]{6}$")))))'; }
provide_in_use() {   # provide_in_use SECTION TOOL ARG -> 0 when ARG names what is in use: choosing it again is a receipt, not a refusal
    [ -n "$3" ] || return 1
    jq -e -s --arg id "$1:show:$3" 'any(.[].rows[]; .id == $id and .sign == "check")' "$TMP/rows.json" >/dev/null 2>&1 && return 0
    case $2 in theme_palette) [ "$3" = "${THEME:-}" ] ;; theme_wallpaper) [ "$3" = "$(wall_name)" ] ;; *) return 1 ;; esac
}
rows_plain() {   # stdin: panel_rows' lines -> the same scrubbed: all of them at once, and only where one holds more past its mark than printable ASCII
    : > "$TMP/rows.plain"
    if LC_ALL=C awk -v kept="$TMP/rows.plain" '{ print > kept; sub(/^[^\t]*\t/, "") } /[^ -~\t]/ { odd = 1 } END { close(kept); exit !odd }'; then scrub_text < "$TMP/rows.plain"; else cat "$TMP/rows.plain"; fi
}
provide_row_line() {   # provide_row_line SECTION MARK TEXT ACTION [GROUP|COLUMN|DATE|SUFFIX|KEY|SIGNAL] -> ID US SIGN US TEXT US TOOL US ARGUMENTS US EXTRAS; SUFFIX tells two rows with one step apart; KEY is a row's own id, SECTION:row:KEY, whatever its words say (v0.176). The parts are scrubbed already (rows_plain), not the line: the scrubber drops US
    case $2 in "$PANEL_DOT") _sg="dot" ;; "$PANEL_RING") _sg="ring" ;; "$PANEL_TICK") _sg="check" ;; "$PANEL_CROSS") _sg="cross" ;; "$PANEL_GO") _sg="opens" ;; *) _sg="blank" ;; esac
    _tx=$3; _ac=$4; _id="$1:$_ac"; _tn=''; _ag='{}'
    if [ "$_ac" = show ]; then _id="$1:show:$_tx"
    elif [ "$_ac" = more ]; then :   # the rest of the section: its children, no tool
    elif action_tool "$1" "$_ac"; then _tn=$_tool
        case $_tool:$_tv in
            theme_palette:|theme_palette:*[!A-Za-z0-9._-]*) _ag=$(tool_args_json "$_tool" "$_tv") ;;
            theme_palette:*) _ag="{\"name\":\"$_tv\"}" ;;   # a theme's row, and there may be hundreds: no process
            *) _ag=$(tool_args_json "$_tool" "$_tv") ;;
        esac
    fi
    _dt=''; _sx=''; _ky=''
    case ${5:-} in *'|'*'|'*) _dx=${5#*|}; _dx=${_dx#*|}; _dt=${_dx%%|*}; case $_dx in *'|'*) _dx=${_dx#*|}; _sx=${_dx%%|*}; case $_dx in *'|'*) _ky=${_dx#*|}; _ky=${_ky%%|*} ;; esac ;; esac ;; esac   # the third, fourth and fifth fields, no cut: a group alone has no pipe; a Wi-Fi network's signal is a sixth
    if [ -n "$_ky" ]; then _id="$1:row:$_ky"
    else
        [ -z "$_dt" ] || _id="$_id:$_dt"   # a dated row's id is its own (two reminders may share a name)
        [ -z "$_sx" ] || _id="$_id:$_sx"
    fi
    printf '%s\n' "$_id$US$_sg$US$_tx$US$_tn$US$_ag$US${5:-}"
}
provide_clock_rows() {   # the calendar's clock: the timers and the stopwatch (#a5-timer), then one row that opens the time's settings
    _pcs=$(time_sync_short)
    provide_rows clock settings | jq -c --arg state "$(time_zone)${_pcs:+, $_pcs}" --argjson ends "$(timer_ends)" --argjson since "$(stopwatch_since)" '{title: "clock", state: $state,
        rows: ([.rows[] | select(.id | startswith("clock:row:timer-"))
                | (.tool.arguments.name // "") as $i | if (.tool.name // "") == "timer_pause" and $ends[$i] != null then .until = $ends[$i] else . end
                | if .id == "clock:row:timer-stopwatch" and $since != null then .since = $since else . end]
            + [{id: "clock:settings", sign: "opens", text: "time", tool: null, more: [], columns: [$state], children: "spark-shell://clock/rows/settings", group: null}])}
        | .short = [.rows[].id]'
}
provide_title() { [ "$1" != about ] || return 0; [ "$1" != system ] || return 0; [ "$1" != files ] || { files_home_state; return; }; [ "$1" != display ] || { display_state; return; }; panel_title "$1" | sed -n 1p | sed "s/^$1 *//" | scrub_text; }

tool_args_bad() {   # tool_args_bad ARGUMENTS -> why they do not fit the tool (tool_spec's _tp, _tk, _tq and _te), nothing when they do
    case $_ts:$_ta in firewall:read) ;; vpn:*|firewall:*)
        _cb=$(printf '%s' "$1" | python3 -I "$REPO/lib/${_ts}_contract.py" check "${_ts}_$(printf '%s' "$_ta" | tr - _)") && [ -z "$_cb" ] && return
        printf '%s\n' "${_cb:-the arguments could not be checked}"   # a checker that ends without a reason refuses too
        return ;;
    esac
    case $_ts:$_ta in files:rename|files:move|files:trash)
        printf '%s' "$1" | jq -e '((has("replaced") | not) or (has("expected") and (has("there") | not))) and (if has("expected") then (.expected | type == "string" and test("^[0-9a-f]{64}$")) else true end)' >/dev/null 2>&1 \
            || { echo "$(tl 'expected is a file version from an undo receipt')"; return; }
        set -- "$(printf '%s' "$1" | jq -c 'del(.expected)')" ;;
    esac
    if [ "$_ts:$_ta" = files:compress ]; then   # with: the other items of path's folder, each a whole path
        printf '%s' "$1" | jq -e 'if has("with") then (.with | type == "array" and length <= 1000 and all(.[]; type == "string" and startswith("/") and length <= 4096 and (test("[\u0000-\u001f\u007f]") | not))) else true end' >/dev/null 2>&1 \
            || { echo "$(tl 'with is a list of paths, 1000 at most')"; return; }
        set -- "$(printf '%s' "$1" | jq -c 'del(.with)')"
    fi
    if [ "$_ts:$_ta" = notes:append ]; then   # a note's path in the notes folder, any depth: notes_note holds it there
        printf '%s' "$1" | jq -r 'if type != "object" then "arguments are an object"
            elif keys != ["name","text"] or (.name | type) != "string" or (.text | type) != "string" then "append takes name and text"
            elif (.name | length) < 1 or (.name | length) > 4096 or (.name | test("[\u0000-\u001f\u007f-\u009f]")) then "name is the note'"'"'s path in the notes folder"
            elif (.text | length) < 1 or (.text | length) > 16384 or (.text | test("[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f]")) then "text is 1 to 16384 characters; only tabs and line breaks are allowed controls"
            else "" end'
        return
    fi
    printf '%s' "$1" | jq -r --arg p "$_tp" --arg k "$_tk" --arg q "$_tq" --arg x "$_te" --arg s "$_ts" '
        def plain: test("^[^\u0000-\u001f\u007f-\u009f'"$SCRUB_UNSEEN"']{1,256}$");
        ($x | split(" ") | map(select(. != "") | split(":") | [(.[0] | rtrimstr("?")), .[1], (.[0] | endswith("?"))])) as $xs | ($xs | map(.[0])) as $xk | . as $a |
        [$xs[] | select(.[1] != "text" and .[1] != "seconds" and .[1] != "pixels" and (.[2] | not))] as $xr | [$xs[] | select(. as $e | $a | has($e[0]))] as $xp |   # the extras a call must give; the ones this call gave
        if type != "object" then "arguments are an object"
        elif (keys - ([$p, $q] + $xk | map(select(. != "")))) != [] then "no argument " + ((keys - ([$p, $q] + $xk | map(select(. != ""))))[0])
        elif $p != "" and (has($p) | not) then "missing " + $p
        elif $q != "" and has($q) and ((.[$q] | type) != "string" or (.[$q] | length) > 256 or (.[$q] | test("[\u0000-\u001f\u007f]"))) then "the password is one line of text, 256 characters at most"
        elif ([$xr[] | select(. as $e | $a | has($e[0]) | not)] | length) > 0 then "missing " + ([$xr[] | select(. as $e | $a | has($e[0]) | not)][0][0])
        elif ([$xp[] | select(.[1] != "text" and .[1] != "name" and .[1] != "filename" and .[1] != "path" and .[1] != "coordinate" and .[1] != "scale" and .[1] != "mode" and .[1] != "port" and .[1] != "net" and .[1] != "token" and .[1] != "seconds" and .[1] != "pixels" and .[1] != "art" and .[1] != "color" and .[1] != "secret" and .[1] != "user" and .[1] != "choice" and .[1] != "ppd") | . as $e | select((($e[1] | split("|")) | index([$a[$e[0]]])) | not)] | length) > 0 then ([$xp[] | select(.[1] != "text" and .[1] != "name" and .[1] != "filename" and .[1] != "path" and .[1] != "coordinate" and .[1] != "scale" and .[1] != "mode" and .[1] != "port" and .[1] != "net" and .[1] != "token" and .[1] != "seconds" and .[1] != "pixels" and .[1] != "art" and .[1] != "color" and .[1] != "secret" and .[1] != "user" and .[1] != "choice" and .[1] != "ppd") | . as $e | select((($e[1] | split("|")) | index([$a[$e[0]]])) | not)][0] | .[0] + " is one of " + (.[1] | split("|") | join(", ")))
        elif any($xp[]; . as $e | .[1] == "filename" and (($a[$e[0]] | type) != "string" or ($a[$e[0]] | length) < 1 or ($a[$e[0]] | length) > 255 or ($a[$e[0]] | test("[\u0000-\u001f\u007f/]")))) then "name is one name, no slash, 255 characters at most"
        elif any($xp[]; . as $e | .[1] == "user" and (($a[$e[0]] | type) != "string" or ($a[$e[0]] | length) > 64 or (($a[$e[0]] | length) > 0 and (($a[$e[0]] | plain | not) or ($a[$e[0]] | test("=")))))) then "user is a user name, 64 characters at most, no ="
        elif any($xp[]; . as $e | .[1] == "choice" and (($a[$e[0]] | type) != "string" or ($a[$e[0]] | test("^[A-Za-z0-9_.+-]{1,64}$") | not))) then "value is one of the values the printer page lists"
        elif any($xp[]; . as $e | .[1] == "ppd" and ($a | has($e[0])) and (($a[$e[0]] | type) != "string" or ($a[$e[0]] | test("^[!-~]{1,256}$") | not))) then "driver is an installed driver as lpinfo -m names it"
        elif any($xp[]; . as $e | .[1] == "secret" and (($a[$e[0]] | type) != "string" or ($a[$e[0]] | length) > 1024 or ($a[$e[0]] | test("[\u0000-\u001f\u007f]")))) then "a password is one line, 1024 characters at most"
        elif any($xp[]; . as $e | .[1] == "path" and (($a[$e[0]] | type) != "string" or ($a[$e[0]] | startswith("/") | not) or ($a[$e[0]] | length) > 4096 or ($a[$e[0]] | test("[\u0000-\u001f\u007f]")))) then "to is a whole path, plain text"
        elif any($xp[]; . as $e | .[1] == "art" and (($a[$e[0]] | type) != "string" or ($a[$e[0]] != "none" and (($a[$e[0]] | startswith("/") | not) or ($a[$e[0]] | length) > 4096 or ($a[$e[0]] | test("[\u0000-\u001f\u007f]")))))) then "path is a whole path, or none"
        elif any($xp[]; . as $e | .[1] == "color" and (($a[$e[0]] | type) != "string" or ($a[$e[0]] | length) > 40 or ($a[$e[0]] | plain | not))) then "color is #rrggbb or a color'"'"'s name, 40 characters at most"
        elif ([$xs[] | select(.[1] == "text" or .[1] == "name") | . as $e | select(($a | has($e[0])) and ((($a[$e[0]] | type) != "string") or (($a[$e[0]] | length) > 40) or (($a[$e[0]]) | plain | not)))] | length) > 0 then ([$xs[] | select(.[1] == "text" or .[1] == "name") | .[0]][0]) + " is plain text, 40 characters at most"
        elif any($xs[]; . as $e | .[1] == "token" and ($a[$e[0]] | type != "string" or (test("^[0-9a-f]{16}$") | not))) then "trial is the exact pending trial token"
        elif any($xs[]; . as $e | .[1] == "coordinate" and ($a[$e[0]] | type != "number" or . < -65535 or . > 65535 or . != floor)) then "coordinates are whole numbers, -65535 to 65535"
        elif any($xs[]; . as $e | .[1] == "scale" and (if ($a[$e[0]] | type) != "string" then true else ($a[$e[0]] | length) > 16 or ($a[$e[0]] | test("^[0-9]+([.][0-9]+)?$") | not) or (($a[$e[0]] | tonumber? // 0) <= 0) end)) then "scale is a positive decimal"
        elif any($xs[]; . as $e | .[1] == "mode" and (($a[$e[0]] | type) != "string" or ($a[$e[0]] | test("^[0-9]{2,5}x[0-9]{2,5}(@[0-9]{1,4}([.][0-9]{1,3})?Hz)?$") | not))) then "mode is WIDTHxHEIGHT or WIDTHxHEIGHT@REFRESHHz"
        elif any($xs[]; . as $e | .[1] == "net" and (($a[$e[0]] | type) != "string" or ($a[$e[0]] | test("^[A-Za-z0-9.,:/-]{1,128}$") | not))) then "network values are addresses, none or auto"
        elif any($xs[]; . as $e | .[1] == "seconds" and ($a | has($e[0])) and (($a[$e[0]] | type) != "number" or $a[$e[0]] < 0 or $a[$e[0]] > 86400)) then "at is a number of seconds, 0 to 86400"
        elif any($xs[]; . as $e | .[1] == "pixels" and ($a | has($e[0])) and (($a[$e[0]] | type) != "number" or $a[$e[0]] < 0 or $a[$e[0]] > 65535 or $a[$e[0]] != ($a[$e[0]] | floor))) then "x, y, w and h are whole numbers of pixels, 0 to 65535"
        elif any($xp[]; . as $e | .[1] == "port" and (($a[$e[0]] | type) != "string" or ($a[$e[0]] | test("^[A-Za-z0-9_.:-]{1,80}$") | not))) then ([$xp[] | select(. as $e | .[1] == "port" and (($a[$e[0]] | type) != "string" or ($a[$e[0]] | test("^[A-Za-z0-9_.:-]{1,80}$") | not)))][0][0]) + " is a connected screen port"
        elif $p == "" then ""
        elif $k == "level" then (if (.[$p] | type) == "number" and .[$p] == (.[$p] | floor) and .[$p] >= 0 and .[$p] <= 100 then "" else $p + " is a whole number, 0 to 100" end)
        elif $k == "delta" then (if (.[$p] | type) == "number" and .[$p] == (.[$p] | floor) and .[$p] >= -100 and .[$p] <= 100 then "" else $p + " is a whole number of percentage points, -100 to 100" end)
        elif $k == "bright" then (if ((.[$p] | type) == "string" and (.[$p] | test("^(up|down|[1-9][0-9]?|100)$"))) then "" else $p + " is up, down or a whole number, 1 to 100" end)
        elif $k == "minutes" then (if ((.[$p] | type) == "number" and .[$p] == (.[$p] | floor) and .[$p] >= 0 and .[$p] <= 999) then "" else $p + " is a whole number of minutes, 0 to 999" end)
        elif $k == "speed" then (if (.[$p] | type) == "number" and .[$p] >= -1 and .[$p] <= 1 then "" else $p + " is a number, -1 to 1" end)
        elif $k == "delay" then (if (.[$p] | type) == "number" and .[$p] == (.[$p] | floor) and .[$p] >= 100 and .[$p] <= 2000 then "" else $p + " is a whole number, 100 to 2000" end)
        elif $k == "alpha" then (if (.[$p] | type) == "number" and .[$p] >= 0 and .[$p] <= 1 then "" else $p + " is a number, 0 to 1" end)
        elif $k == "path" then (if (.[$p] | type) == "string" and (.[$p] | startswith("/")) and (.[$p] | length) <= 4096 and (.[$p] | test("[\u0000-\u001f\u007f]") | not) then "" else $p + " is a whole path, plain text" end)
        elif $k == "art" then (if .[$p] == "none" or ((.[$p] | type) == "string" and (.[$p] | startswith("/")) and (.[$p] | length) <= 4096 and (.[$p] | test("[\u0000-\u001f\u007f]") | not)) then "" else $p + " is a whole path, or none" end)
        elif (.[$p] | type) != "string" or ((.[$p]) | plain | not) then $p + " is plain text, 256 characters at most"
        elif $p == "address" and $s == "storage" and (.[$p] | contains("=")) then "address is a share'"'"'s address, which has no ="   # its step ends with settings: none hides in it
        elif $p == "address" and $s == "printers" and (.[$p] | contains(" ")) then "address is one word: a printer'"'"'s name or number on the network, or a URI"   # a URI may hold = (dnssd ?uuid=); its step splits at spaces
        elif ($k | contains("|")) and (.[$p] as $x | $k | split("|") | any(. == $x) | not) then $p + " is one of " + ($k | split("|") | join(", "))
        else "" end
        + (if $q != "" and has($q) and ((.[$q] | type) != "string" or (.[$q] | length) > 256) then "; " + $q + " is text, 256 characters at most" else "" end)'
}
