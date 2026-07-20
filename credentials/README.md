# Google service account setup

The app needs a Google service account so it can create and write Sheets
on your behalf. One-time setup, ~5 minutes:

1. Go to https://console.cloud.google.com/ and create a project (or reuse one).
2. Enable two APIs for that project:
   - Google Sheets API
   - Google Drive API
3. Go to **APIs & Services -> Credentials -> Create Credentials -> Service account**.
   Give it any name (e.g. `sheet-tool`).
4. Open the new service account -> **Keys** tab -> **Add key -> Create new key -> JSON**.
   This downloads a `.json` file.
5. Rename it `service_account.json` and place it in this `credentials/` folder.

That's it — no domain-wide delegation or org admin approval needed for
this internal use case, since the app shares each sheet after creating it
(see `SHARE_MODE` in `.env`).

## One more required step: give it a place to save files

Service accounts have **0 GB of their own Drive storage**. If you skip
this, creating a sheet fails with a 403 "storage quota exceeded" error the
moment it tries to save.

6. In your own Google Drive, create a folder (e.g. "Sheet Tool Output").
7. Right-click it -> **Share** -> paste in the service account's email
   (the `client_email` field inside `service_account.json`, looks like
   `something@your-project.iam.gserviceaccount.com`) -> role **Editor**.
8. Open that folder in Drive and copy the ID from its URL:
   `https://drive.google.com/drive/folders/`**`<this part is the ID>`**
9. Put that ID into `.env` as `DRIVE_FOLDER_ID=...`

Now every sheet the tool creates lands inside that folder in your Drive,
and counts against your own storage quota instead of failing.

**Note:** `service_account.json` is your app's private key. Don't commit it
to git or share it outside the team. A `.gitignore` entry is already set
up for it.