$root = $PSScriptRoot

wt.exe -w 0 `
    new-tab --title "Backend" -d "$root\backend" powershell -NoExit -Command ".\.venv\Scripts\uvicorn.exe main:app --reload" `
    `; split-pane --title "Frontend" -d "$root\frontend" powershell -NoExit -Command "npm run dev"
