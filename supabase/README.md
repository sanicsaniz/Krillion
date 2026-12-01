# Turning on accounts and leaderboards

The game works without this. Accounts and the Leaderboards button appear once these steps are done.

1. Create a free project at [supabase.com](https://supabase.com). Any name and region is fine.
2. Open **SQL Editor → New query**, paste all of [`schema.sql`](schema.sql), and click **Run**.
3. Open **Authentication → Sign In / Providers → Email** and turn **off** "Confirm email". Players sign up with a username, so there's no real email to confirm.
4. Open **Project Settings → API** and copy:
   - the **Project URL** (like `https://abcd1234.supabase.co`)
   - the **anon public** key
5. Put both into `index.html` near the line `// ================= accounts + leaderboards`:
   ```js
   const SUPABASE_URL = "https://abcd1234.supabase.co";
   const SUPABASE_ANON_KEY = "eyJ...";
   ```
   The anon key is meant to be public. The rules in `schema.sql` only let signed-in players add their own scores, and nobody can edit or delete scores.

Never put the **service_role** key in the page.

## Notes

- Rarity is live: every locked-in answer adds a pick to `answer_counts`. Scores start from the built-in estimates and lean on real picks as they come in (about half real data after 50 plays of a prompt). If you ran an older copy of `schema.sql`, run the new one again; it's safe to re-run.

- Scores are worked out in the browser, so a determined player could send a fake score. Fine for friends; not cheat-proof.
- There's no password reset, because there are no real emails. You can delete a player in **Authentication → Users**.
