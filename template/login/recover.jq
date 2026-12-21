# One connector to enable at login or on the desktop, only when all
# are disabled. An active screen asleep on its idle timer still counts.
select(type == "array" and all(.[]; .active == false))
| map(.name | strings | select(test("\\A[A-Za-z0-9_.:-]{1,80}\\z")))
| first(.[] | select(test("^(eDP|LVDS|DSI)-"))) // .[0] // empty
