import os, time
from collections import Counter
import aiohttp
import discord
from discord.ext import commands, tasks
from utils import *


class Utility(commands.Cog):
    def __init__(self, bot):
        self.bot, self.s = bot, bot.store
        self.deleted, self.edited, self.reacts = {}, {}, {}

    @commands.Cog.listener()
    async def on_message(self, m):
        if m.author.bot or not m.guild:
            return
        # afk
        afk = self.s.get(m.guild.id, "afk", {})
        if str(m.author.id) in afk and not m.content.lower().startswith(f"{PREFIX}afk"):
            afk.pop(str(m.author.id))
            self.s.set(m.guild.id, "afk", afk)
            await m.channel.send(f"Welcome back {m.author.mention}, AFK removed.", delete_after=6)
        for u in m.mentions:
            a = afk.get(str(u.id))
            if a and u.id != m.author.id:
                await m.channel.send(embed=embed(f"{u.display_name} is AFK: {a['msg']} (<t:{a['t']}:R>)"), delete_after=10)

    # ---------- snipes ----------
    @commands.Cog.listener()
    async def on_message_delete(self, m):
        if m.guild and not m.author.bot:
            self.deleted[m.channel.id] = (m.author, m.content, [a.url for a in m.attachments], time.time())

    @commands.Cog.listener()
    async def on_message_edit(self, b, a):
        if a.guild and not b.author.bot and b.content != a.content:
            self.edited[b.channel.id] = (b.author, b.content, a.content, time.time())

    @commands.Cog.listener()
    async def on_reaction_remove(self, r, u):
        if r.message.guild and not u.bot:
            self.reacts[r.message.channel.id] = (u, str(r.emoji), r.message.jump_url, time.time())

    @commands.command()
    async def snipe(self, ctx):
        d = self.deleted.get(ctx.channel.id)
        if not d:
            return await ctx.send(embed=embed("Nothing to snipe."))
        txt = f"{d[1] or '*no text*'}" + ("\n" + "\n".join(d[2]) if d[2] else "")
        await ctx.send(embed=embed(txt, title=f"{d[0]} deleted:"))

    @commands.command()
    async def editsnipe(self, ctx):
        d = self.edited.get(ctx.channel.id)
        if not d:
            return await ctx.send(embed=embed("Nothing to snipe."))
        await ctx.send(embed=embed(f"**Before:** {d[1]}\n**After:** {d[2]}", title=f"{d[0]} edited:"))

    @commands.command()
    async def reactionsnipe(self, ctx):
        d = self.reacts.get(ctx.channel.id)
        if not d:
            return await ctx.send(embed=embed("Nothing to snipe."))
        await ctx.send(embed=embed(f"{d[0].mention} removed {d[1]} from [this message]({d[2]})"))

    @commands.command()
    @perm("manage_messages")
    async def clearsnipe(self, ctx):
        for d in (self.deleted, self.edited, self.reacts):
            d.pop(ctx.channel.id, None)
        await ctx.send(embed=embed("Snipes cleared."))

    # ---------- misc ----------
    @commands.command()
    async def ping(self, ctx):
        await ctx.send(embed=embed(f"🏓 {round(self.bot.latency * 1000)}ms"))

    @commands.command()
    async def health(self, ctx):
        t = time.perf_counter()
        await self.bot.application_info()
        rest = round((time.perf_counter() - t) * 1000)
        up = int(time.time() - self.bot.started)
        await ctx.send(embed=embed(f"**Gateway:** {round(self.bot.latency*1000)}ms\n**REST:** {rest}ms\n"
                                   f"**Uptime:** {up//86400}d {up%86400//3600}h {up%3600//60}m\n**Guilds:** {len(self.bot.guilds)}",
                                   title="Health"))

    @commands.command()
    async def doctor(self, ctx):
        me, ok = ctx.guild.me, []
        need = ["administrator"] if not me.guild_permissions.administrator else []
        for p in ["ban_members", "kick_members", "manage_roles", "manage_channels", "manage_messages", "moderate_members",
                  "view_audit_log", "move_members", "mute_members", "manage_nicknames", "manage_expressions"]:
            if not getattr(me.guild_permissions, p) and not me.guild_permissions.administrator:
                need.append(p)
        try:
            self.s.set("global", "doctor", time.time())
            db = f"✅ database writable ({self.s.backend})"
        except Exception as e:
            db = f"❌ database: {e}"
        i = self.bot.intents
        lines = [db, f"{'✅' if os.getenv('DISCORD_TOKEN') else '❌'} token loaded",
                 f"{'✅' if i.members and i.message_content else '❌'} members + message content intents",
                 f"{'✅' if not need else '❌'} permissions" + (f" — missing: {', '.join(need)}" if need else ""),
                 f"{'✅' if self.bot.owner_ids else '⚠️'} OWNER_IDS " + ("set" if self.bot.owner_ids else "empty"),
                 f"{'✅' if self.s.get(ctx.guild.id, 'an_log') else '⚠️'} antinuke log channel",
                 f"✅ gateway {round(self.bot.latency*1000)}ms"]
        if (os.getenv("REPL_ID") or os.getenv("REPLIT_DEPLOYMENT")) and self.s.backend == "sqlite":
            lines.append("⚠️ On Replit without `DATABASE_URL`: a Deployment forgets your settings when it redeploys. Add a PostgreSQL database.")
        await ctx.send(embed=embed("\n".join(lines), title="Doctor"))

    @commands.command()
    async def afk(self, ctx, *, status: str = "AFK"):
        afk = self.s.get(ctx.guild.id, "afk", {})
        afk[str(ctx.author.id)] = {"msg": status[:200], "t": int(time.time())}
        self.s.set(ctx.guild.id, "afk", afk)
        await ctx.send(embed=embed(f"{ctx.author.mention} is now AFK: {status[:200]}"))

    @commands.command()
    @perm("manage_expressions")
    async def steal(self, ctx, emoji: discord.PartialEmoji, *, name: str = None):
        if not emoji.is_custom_emoji():
            return await ctx.send(embed=embed("Give me a custom emoji."))
        e = await ctx.guild.create_custom_emoji(name=name or emoji.name, image=await emoji.read())
        await ctx.send(embed=embed(f"Added {e}"))

    @commands.command(aliases=["ui", "whois"])
    async def userinformation(self, ctx, member: discord.Member = None):
        m = member or ctx.author
        st = self.s.get(ctx.guild.id, f"stats:{m.id}", {"msgs": 0, "vc": 0})
        e = embed(f"**ID:** {m.id}\n**Created:** <t:{int(m.created_at.timestamp())}:R>\n"
                  f"**Joined:** <t:{int(m.joined_at.timestamp())}:R>\n**Top role:** {m.top_role.mention}\n"
                  f"**Roles:** {len(m.roles)-1}\n**Messages:** {st['msgs']}\n**Voice:** {st['vc']//3600}h {st['vc']%3600//60}m",
                  title=str(m))
        e.set_thumbnail(url=m.display_avatar.url)
        await ctx.send(embed=e)

    @commands.command()
    async def serverinfo(self, ctx):
        g = ctx.guild
        e = embed(f"**Owner:** <@{g.owner_id}>\n**Members:** {g.member_count}\n**Roles:** {len(g.roles)}\n"
                  f"**Channels:** {len(g.channels)}\n**Boosts:** {g.premium_subscription_count} (tier {g.premium_tier})\n"
                  f"**Created:** <t:{int(g.created_at.timestamp())}:R>\n**ID:** {g.id}", title=g.name)
        if g.icon:
            e.set_thumbnail(url=g.icon.url)
        await ctx.send(embed=e)

    @commands.command()
    async def img(self, ctx, *, query: str):
        key, cx = os.getenv("GOOGLE_API_KEY"), os.getenv("GOOGLE_CSE_ID")
        if not key or not cx:
            return await ctx.send(embed=embed("Image search needs `GOOGLE_API_KEY` and `GOOGLE_CSE_ID` in `.env`."))
        async with aiohttp.ClientSession() as s, s.get("https://www.googleapis.com/customsearch/v1", params={
                "key": key, "cx": cx, "q": query, "searchType": "image", "num": 1, "safe": "active"}) as r:
            data = await r.json()
        items = data.get("items")
        if not items:
            return await ctx.send(embed=embed("No results."))
        e = embed("", title=query)
        e.set_image(url=items[0]["link"])
        await ctx.send(embed=e)


async def setup(bot):
    await bot.add_cog(Utility(bot))

import asyncio, io, os
from collections import Counter
from datetime import datetime, timezone
from typing import Optional
import discord
from discord.ext import commands, tasks
from utils import *
import badges

BAR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "bar.gif")
# default rank rewards use the VC tier roles (run ,vcroles setup); override with ,ladder rank
DEFAULT_RANKS = [(1, 1, "god", "$500"), (2, 3, "boss", "$150"), (4, 10, "premium", "$50")]  # most hours = #1, the rest get the last one


# Reward roles copied from the @take server. Created with NO colour (or reused if a role with that exact name exists).
PRESET_CALLS = [(15, "mod"), (24, "hierarchy"), (40, "arch"), (60, "warlord"), (100, None), (150, "ʚ☆ɞ"), (225, "shield")]
PRESET_TIERS = {"god": "vc god", "boss": "vc boss", "premium": "vc premium"}


def today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def dur(secs):
    h, m = divmod(int(secs) // 60, 60)
    return f"{h}h {m}m" if h else f"{m}m"


def span(a, b):
    return f"#{a}" if a == b else f"#{a} and #{b}" if b == a + 1 else f"#{a} – #{b}"


class Stats(commands.Cog):
    def __init__(self, bot):
        self.bot, self.s = bot, bot.store
        self.msgs = Counter()

    async def cog_load(self):
        self.flush.start()
        self.tick.start()
        self.month.start()

    async def cog_unload(self):
        for t in (self.flush, self.tick, self.month):
            t.cancel()
        self.flush_now()

    # ---------- storage ----------
    def get(self, gid, uid):
        st = {"msgs": 0, "vc": 0, "d": today(), "dm": 0, "dv": 0}
        st.update(self.s.get(gid, f"stats:{uid}", {}))
        if st["d"] != today():
            st.update(d=today(), dm=0, dv=0)
        return st

    def add(self, gid, uid, msgs=0, vc=0):
        st = self.get(gid, uid)
        st["msgs"] += msgs
        st["dm"] += msgs
        st["vc"] += vc
        st["dv"] += vc
        self.s.set(gid, f"stats:{uid}", st)
        return st

    def cfg(self, gid):
        d = self.s.get(gid, "ladder", {})
        return {"calls": d.get("calls", []), "msgs": d.get("msgs", []), "ranks": d.get("ranks")}

    def save(self, gid, cfg):
        self.s.set(gid, "ladder", cfg)

    def ranks(self, g):
        cfg = self.cfg(g.id)
        if cfg["ranks"] is not None:
            return cfg["ranks"]
        ids = self.s.get(g.id, "vcroles", {})
        return [{"a": a, "b": b, "role": ids[t], "label": lab} for a, b, t, lab in DEFAULT_RANKS if t in ids]

    # ---------- tracking ----------
    @commands.Cog.listener()
    async def on_message(self, m):
        if m.guild and not m.author.bot:
            self.msgs[(m.guild.id, m.author.id)] += 1

    def flush_now(self):
        out = {}
        for (gid, uid), n in list(self.msgs.items()):
            out[(gid, uid)] = self.add(gid, uid, msgs=n)
        self.msgs.clear()
        return out

    @tasks.loop(seconds=45)
    async def flush(self):
        for (gid, uid), st in self.flush_now().items():
            g = self.bot.get_guild(gid)
            m = g and g.get_member(uid)
            if m:
                await self.check_awards(m, st)

    @tasks.loop(seconds=60)
    async def tick(self):
        """Credit 60s of call time to everyone currently in a voice channel (AFK channel excluded)."""
        for g in self.bot.guilds:
            for vc in g.voice_channels:
                if vc == g.afk_channel:
                    continue
                for m in vc.members:
                    if not m.bot:
                        await self.check_awards(m, self.add(g.id, m.id, vc=60))

    async def check_awards(self, m, st):
        g, cfg = m.guild, self.cfg(m.guild.id)
        due = [(f"c{c['h']}", c["role"]) for c in cfg["calls"] if c.get("role") and st["vc"] >= c["h"] * 3600]
        due += [(f"m{c['n']}", c["role"]) for c in cfg["msgs"] if st["msgs"] >= c["n"]]
        if not due:
            return
        key = f"lg:{m.id}"
        got = self.s.get(g.id, key, [])
        new = [(t, r) for t, r in due if t not in got]
        if not new:
            return
        give = [r for r in (g.get_role(i) for _, i in new) if r and r not in m.roles and r < g.me.top_role and not r.managed]
        try:
            if give:
                await m.add_roles(*give, reason="ladder reward")
        except discord.HTTPException:
            return
        self.s.set(g.id, key, got + [t for t, _ in new])

    # ---------- month-end rank rewards ----------
    @tasks.loop(minutes=10)
    async def month(self):
        ym = datetime.now(timezone.utc).strftime("%Y-%m")
        for g in self.bot.guilds:
            last = self.s.get(g.id, "ladder_month")
            if last != ym:
                self.s.set(g.id, "ladder_month", ym)
                if last is not None:
                    try:
                        await self.award(g)
                    except discord.HTTPException:
                        pass

    @flush.before_loop
    @tick.before_loop
    @month.before_loop
    async def _ready(self):
        await self.bot.wait_until_ready()

    async def award(self, g):
        ranks = self.ranks(g)
        if not ranks:
            return 0
        for uid, rids in self.s.get(g.id, "ladder_awarded", {}).items():
            m = g.get_member(int(uid))
            rs = [r for r in (g.get_role(i) for i in rids) if r and m and r in m.roles]
            if rs:
                try:
                    await m.remove_roles(*rs, reason="leaderboard month end")
                except discord.HTTPException:
                    pass
        rows = sorted(((int(k.split(":")[1]), v.get("vc", 0)) for k, v in self.s.items(g.id, "stats:")), key=lambda x: -x[1])
        rows = [(u, v) for u, v in rows if v > 0 and g.get_member(u) and not g.get_member(u).bot][:max(r["b"] for r in ranks)]
        new = {}
        for pos, (uid, _) in enumerate(rows, start=1):
            m = g.get_member(uid)
            for r in ranks:
                role = g.get_role(r["role"])
                if r["a"] <= pos <= r["b"] and role and role not in m.roles and role < g.me.top_role:
                    try:
                        await m.add_roles(role, reason=f"leaderboard #{pos}")
                        new.setdefault(str(uid), []).append(role.id)
                    except discord.HTTPException:
                        pass
        self.s.set(g.id, "ladder_awarded", new)
        return len(rows)

    # ---------- ,stats ----------
    def rank_info(self, g, st):
        """-> (call rank or None, chat rank or None, #ranked in calls, #ranked in chat). Rank 1 is the best, never lower than 1."""
        items = [v for _, v in self.s.items(g.id, "stats:")]
        vcs = [v.get("vc", 0) for v in items if v.get("vc", 0) > 0]
        chats = [v.get("msgs", 0) for v in items if v.get("msgs", 0) > 0]
        vr = 1 + sum(1 for v in vcs if v > st["vc"]) if st["vc"] > 0 else None
        cr = 1 + sum(1 for v in chats if v > st["msgs"]) if st["msgs"] > 0 else None
        return vr, cr, len(vcs), len(chats)

    def build(self, g, m):
        st, cfg = self.get(g.id, m.id), self.cfg(g.id)
        vc, msgs = st["vc"], st["msgs"]
        vr, cr, n_vc, n_chat = self.rank_info(g, st)
        ok = "✅"

        def role(i):
            r = g.get_role(i)
            return r.mention if r else "*deleted role*"

        def call_line(c, done):
            txt = f"Receive {role(c['role'])} at **{c['h']}h**" if c.get("role") else f"{c.get('label') or 'Reward'} at **{c['h']}h**"
            return f"{ok} {txt}" if done else txt

        calls = sorted(cfg["calls"], key=lambda c: (not c.get("role"), c["h"]))  # role rewards by hours, then text-only ones
        got = [c for c in calls if c["h"] * 3600 <= vc]
        todo = [c for c in calls if c["h"] * 3600 > vc]
        tgt = next((c for c in sorted(todo, key=lambda c: c["h"]) if c.get("role")), None)

        L = ["📲 **In call**", f"**{dur(vc)}**"]
        if vr and vr <= 100:
            L.append(f"#{vr}")
        L += [f"{dur(st['dv'])} today", "📱 **Messages**", f"**{msgs:,}**"]
        if cr and cr <= 100:
            L.append(f"📱 #{cr}")
        L.append(f"{st['dm']:,} today")
        if tgt:  # the Calls block disappears once every call role is unlocked
            L += ["📲 **Calls**", "— currently trying to get this role —", f"Receive {role(tgt['role'])} at **{tgt['h']}h**",
                  f"📞 **{dur(tgt['h'] * 3600 - vc)} remaining**"]
        ms = sorted(cfg["msgs"], key=lambda c: c["n"])
        nxt = next((c for c in ms if c["n"] > msgs), None)
        if nxt:
            L += ["💬 **Messages**", f"Receive {role(nxt['role'])} at **{nxt['n']:,}** messages", f"📞 {nxt['n'] - msgs:,} remaining"]
        elif ms:
            L += ["💬 **Messages**", f"{ok} Receive {role(ms[-1]['role'])} at **{ms[-1]['n']:,}** messages"]
        L.append("**Locked**")
        L.append(f"**You're not ranked yet out of {n_vc:,}.**" if not vr else f"**You're currently #{vr:,} out of {max(n_vc, 1):,}.**")
        L += [call_line(c, False) for c in todo if c is not tgt]
        for r in self.ranks(g):
            txt = f"Receive {role(r['role'])}" + (f" ({r['label']})" if r.get("label") else "") + f" at {span(r['a'], r['b'])}"
            L.append(f"{ok} **{txt}**" if vr and r["a"] <= vr <= r["b"] else txt)
        L += ["• **Receive at end of month.**", f"Type {PREFIX}lb for the leaderboard", "**Make sure keep your vc hours up!**"]
        if got:
            L.append("**Unlocked**")
            L += [call_line(c, True) for c in got]
        e = embed("\n".join(L))
        e.set_author(name=m.display_name, icon_url=m.display_avatar.url)
        return e, vr, cr

    async def send_stats(self, ctx, m):
        e, vr, cr = self.build(ctx.guild, m)
        # top 100 in calls or chat: CALL/MSG badge image + a bar in that tier's colour (call rank first); everyone else: blue bar
        tint = vr if vr and vr <= 100 else (cr if cr and cr <= 100 else None)
        files = []
        bar = badges.bar_path(badges.tier(tint)[0])
        if os.path.exists(bar):
            e.set_image(url="attachment://bar.gif")
            files.append(discord.File(bar, filename="bar.gif"))
        if tint:
            try:
                png = await asyncio.to_thread(badges.combo_png, vr, cr)
                e.set_thumbnail(url="attachment://rank.png")
                files.append(discord.File(io.BytesIO(png), filename="rank.png"))
            except Exception:  # Pillow missing etc. -> still show the stats
                pass
        await ctx.send(embed=e, files=files)

    @commands.command()
    async def stats(self, ctx, member: discord.Member = None):
        self.flush_now()
        await self.send_stats(ctx, member or ctx.author)

    @commands.command(aliases=["leaderboard"])
    async def lb(self, ctx):
        self.flush_now()
        items = self.s.items(ctx.guild.id, "stats:")

        def top(key, fmt):
            rows = sorted(((k.split(":")[1], v.get(key, 0)) for k, v in items), key=lambda x: -x[1])
            return "\n".join(f"{i}. <@{u}> — {fmt(n)}" for i, (u, n) in enumerate([r for r in rows if r[1] > 0][:10], start=1)) or "No data yet."

        await ctx.send(embed=embed(f"📲 **In call**\n{top('vc', dur)}\n📱 **Messages**\n{top('msgs', lambda n: f'{n:,}')}", title="Leaderboard"))

    # ---------- ,ladder config ----------
    @commands.group(invoke_without_command=True)
    @perm("manage_guild")
    async def ladder(self, ctx):
        g, cfg = ctx.guild, self.cfg(ctx.guild.id)
        calls = "\n".join(f"{c['h']}h → {('<@&%s>' % c['role']) if c.get('role') else c.get('label')}" for c in sorted(cfg["calls"], key=lambda c: c["h"])) or "none"
        msgs = "\n".join(f"{c['n']:,} msgs → <@&{c['role']}>" for c in sorted(cfg["msgs"], key=lambda c: c["n"])) or "none"
        ranks = "\n".join(f"{span(r['a'], r['b'])} → <@&{r['role']}> {r.get('label') or ''}" for r in self.ranks(g)) or "none (run `,vcroles setup`)"
        await ctx.send(embed=embed(
            f"**Call hours**\n{calls}\n\n**Messages**\n{msgs}\n\n**Month-end ranks**\n{ranks}\n\n"
            f"`{PREFIX}ladder calls <hours> [@role] [label]`\n`{PREFIX}ladder messages <count> @role`\n"
            f"`{PREFIX}ladder rank <from> <to> @role [label]`\n`{PREFIX}ladder remove calls|messages|rank <number>`\n"
            f"`{PREFIX}ladder award` (run month-end now)", title="Ladder"))

    async def apply_preset(self, g):
        """Create (or reuse by name) the reward roles with NO colour and fill in the whole ladder. Returns skipped names."""
        skipped = []

        async def role_named(name):
            r = discord.utils.find(lambda x: x.name.lower() == name.lower() and not x.is_default(), g.roles)
            if r and (dangerous(r.permissions) or r.managed):
                skipped.append(name)  # never auto-hand-out a role that has staff permissions
                return None
            return r or await g.create_role(name=name, colour=discord.Colour.default(), reason="ladder preset")

        cfg = self.cfg(g.id)
        for h, name in PRESET_CALLS:
            if name is None:
                entry = {"h": h, "role": None, "label": "earn $$$ button"}
            else:
                r = await role_named(name)
                if not r:
                    continue
                entry = {"h": h, "role": r.id, "label": None}
            cfg["calls"] = [c for c in cfg["calls"] if c["h"] != h] + [entry]
        r = await role_named("Pics")
        if r:
            cfg["msgs"] = [c for c in cfg["msgs"] if c["n"] != 1000] + [{"n": 1000, "role": r.id}]
        ids = self.s.get(g.id, "vcroles", {})
        for t, name in PRESET_TIERS.items():
            if not g.get_role(ids.get(t, 0)):
                r = await role_named(name)
                if r:
                    ids[t] = r.id
        self.s.set(g.id, "vcroles", ids)
        # #1 = most call hours. The rest of the top 10 get the lowest reward.
        cfg["ranks"] = [{"a": a, "b": b, "role": ids[t], "label": lab} for a, b, t, lab in DEFAULT_RANKS if t in ids]
        self.save(g.id, cfg)
        return skipped

    async def autosetup(self, g):
        """The bot 'comes with' the roles: on first start / when it joins a server it creates them (set AUTO_SETUP=0 to turn off)."""
        if os.getenv("AUTO_SETUP", "1") == "0" or self.s.get(g.id, "ladder_auto") or not g.me:
            return
        cfg = self.cfg(g.id)
        if cfg["calls"] or cfg["msgs"] or cfg["ranks"] is not None:  # already set up by hand: leave it alone
            self.s.set(g.id, "ladder_auto", True)
            return
        if not g.me.guild_permissions.manage_roles:
            return
        try:
            await self.apply_preset(g)
        except discord.HTTPException:
            return
        self.s.set(g.id, "ladder_auto", True)
        ch = g.system_channel
        if ch and ch.permissions_for(g.me).send_messages:
            try:
                await ch.send(embed=embed("Set up the call-hour reward roles (no colour) and the top-10 rewards. Try `%sstats`." % PREFIX))
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_ready(self):
        for g in self.bot.guilds:
            await self.autosetup(g)

    @commands.Cog.listener()
    async def on_guild_join(self, g):
        await self.autosetup(g)

    @ladder.command(name="preset")
    async def l_preset(self, ctx):
        """Create the @take reward roles (0 colour) and fill in the whole ladder."""
        note = await ctx.send(embed=embed("Setting up the reward roles…"))
        skipped = await self.apply_preset(ctx.guild)
        txt = "Done. Roles were created with no colour (or reused when the name already existed). Run `,stats` to see the full ladder."
        if skipped:
            txt += "\n\nSkipped (existing role has staff permissions): " + ", ".join(skipped) + f" — set those yourself with `{PREFIX}ladder calls <hours> @role`."
        await note.edit(embed=embed(txt))

    @ladder.command(name="calls")
    async def l_calls(self, ctx, hours: int, role: Optional[discord.Role] = None, *, label: str = None):
        if not role and not label:
            return await ctx.send(embed=embed("Give a role, or a label like `earn $$$ button`."))
        cfg = self.cfg(ctx.guild.id)
        cfg["calls"] = [c for c in cfg["calls"] if c["h"] != hours] + [{"h": hours, "role": role.id if role else None, "label": label}]
        self.save(ctx.guild.id, cfg)
        await ctx.send(embed=embed(f"{hours}h → {role.mention if role else label}"))

    @ladder.command(name="messages")
    async def l_msgs(self, ctx, count: int, role: discord.Role):
        cfg = self.cfg(ctx.guild.id)
        cfg["msgs"] = [c for c in cfg["msgs"] if c["n"] != count] + [{"n": count, "role": role.id}]
        self.save(ctx.guild.id, cfg)
        await ctx.send(embed=embed(f"{count:,} messages → {role.mention}"))

    @ladder.command(name="rank")
    async def l_rank(self, ctx, first: int, last: int, role: discord.Role, *, label: str = None):
        cfg = self.cfg(ctx.guild.id)
        cur = self.ranks(ctx.guild)
        cfg["ranks"] = [r for r in cur if r["a"] != first] + [{"a": first, "b": max(first, last), "role": role.id, "label": label}]
        cfg["ranks"].sort(key=lambda r: r["a"])
        self.save(ctx.guild.id, cfg)
        await ctx.send(embed=embed(f"{span(first, max(first, last))} → {role.mention} {label or ''}"))

    @ladder.command(name="remove")
    async def l_remove(self, ctx, kind: str, number: int):
        cfg, k = self.cfg(ctx.guild.id), kind.lower()
        if k == "calls":
            cfg["calls"] = [c for c in cfg["calls"] if c["h"] != number]
        elif k in ("messages", "msgs"):
            cfg["msgs"] = [c for c in cfg["msgs"] if c["n"] != number]
        elif k == "rank":
            cfg["ranks"] = [r for r in self.ranks(ctx.guild) if r["a"] != number]
        else:
            return await ctx.send(embed=embed("Use `calls`, `messages` or `rank`."))
        self.save(ctx.guild.id, cfg)
        await ctx.send(embed=embed("Removed."))

    @ladder.command(name="award")
    async def l_award(self, ctx):
        n = await self.award(ctx.guild)
        await ctx.send(embed=embed(f"Month-end rewards given to the top {n} members." if n else "Nothing to award (no ranks set or no call time yet)."))


async def setup(bot):
    await bot.add_cog(Stats(bot))

import time
import discord
from discord.ext import commands
from utils import *


class Backup(commands.Cog):
    def __init__(self, bot):
        self.bot, self.s = bot, bot.store
        self.pending = {}

    async def snapshot(self, g):
        def ow(ch):
            out = []
            for t, o in ch.overwrites.items():
                a, d = o.pair()
                isr = isinstance(t, discord.Role)
                out.append({"role": isr, "name": t.name if isr else None, "id": t.id, "allow": a.value, "deny": d.value})
            return out

        chans = []
        for c in sorted(g.channels, key=lambda c: c.position):
            if isinstance(c, (discord.TextChannel, discord.VoiceChannel, discord.StageChannel)):
                chans.append({"name": c.name, "type": c.type.value, "cat": c.category.name if c.category else None, "ow": ow(c),
                              "topic": getattr(c, "topic", None), "nsfw": getattr(c, "nsfw", False),
                              "slow": getattr(c, "slowmode_delay", 0), "limit": getattr(c, "user_limit", 0),
                              "bitrate": getattr(c, "bitrate", 64000)})
        return {"name": g.name, "owner": g.owner_id, "ts": int(time.time()),
                "everyone": g.default_role.permissions.value,
                "roles": [{"name": r.name, "color": r.color.value, "hoist": r.hoist, "mention": r.mentionable,
                           "perms": r.permissions.value, "pos": r.position}
                          for r in g.roles if not r.is_default() and not r.managed],
                "cats": [{"name": c.name, "ow": ow(c)} for c in g.categories], "chans": chans}

    async def restore(self, g, data, notify):
        for c in list(g.channels):
            try:
                await c.delete(reason="restore")
            except discord.HTTPException:
                pass
        for r in list(g.roles):
            if not r.is_default() and not r.managed and r < g.me.top_role:
                try:
                    await r.delete(reason="restore")
                except discord.HTTPException:
                    pass
        await g.default_role.edit(permissions=discord.Permissions(data["everyone"]))
        rmap = {}
        for r in sorted(data["roles"], key=lambda r: -r["pos"]):
            try:
                rmap[r["name"]] = await g.create_role(name=r["name"], colour=discord.Colour(r["color"]), hoist=r["hoist"],
                                                      mentionable=r["mention"], permissions=discord.Permissions(r["perms"]))
            except discord.HTTPException:
                pass

        def build(ovs):
            out = {}
            for o in ovs:
                if o["role"]:
                    t = g.default_role if o["name"] == "@everyone" else rmap.get(o["name"])
                else:
                    t = g.get_member(o["id"])
                if t:
                    out[t] = discord.PermissionOverwrite.from_pair(discord.Permissions(o["allow"]), discord.Permissions(o["deny"]))
            return out

        cmap = {}
        for c in data["cats"]:
            cmap[c["name"]] = await g.create_category(c["name"], overwrites=build(c["ow"]))
        first_text = None
        for c in data["chans"]:
            cat, ow = cmap.get(c["cat"]), build(c["ow"])
            if c["type"] == 2:
                await g.create_voice_channel(c["name"], category=cat, overwrites=ow, user_limit=c["limit"] or 0,
                                             bitrate=min(c["bitrate"], g.bitrate_limit))
            elif c["type"] == 13:
                await g.create_stage_channel(c["name"], category=cat, overwrites=ow)
            else:
                t = await g.create_text_channel(c["name"], category=cat, overwrites=ow, topic=c["topic"],
                                                nsfw=c["nsfw"], slowmode_delay=c["slow"])
                first_text = first_text or t
        await notify(first_text)

    @commands.group(invoke_without_command=True)
    async def backup(self, ctx):
        await ctx.send(embed=embed("\n".join(f"`{PREFIX}{c}`" for c in
                                             ["save", "load <server_id>", "confirm", "backups", "deletebackup <server_id>", "autorole"]),
                                   title="💾 Backup"))

    async def owner_only(self, ctx):
        if ctx.author.id in (ctx.guild.owner_id, *self.bot.owner_ids):
            return True
        await ctx.send(embed=embed("Server owner only."))
        return False

    @commands.command()
    async def save(self, ctx):
        if not await self.owner_only(ctx):
            return
        data = await self.snapshot(ctx.guild)
        self.s.set("global", f"backup:{ctx.guild.id}", data)
        await ctx.send(embed=embed(f"Saved **{data['name']}** — {len(data['roles'])} roles, {len(data['chans'])} channels.\n"
                                   f"Server ID: `{ctx.guild.id}`"))

    @commands.command()
    async def backups(self, ctx):
        rows = []
        for k in self.s.keys("global", "backup:"):
            d = self.s.get("global", k)
            if d and d["owner"] == ctx.author.id:
                rows.append(f"**{d['name']}** — `{k.split(':')[1]}` — <t:{d['ts']}:R>")
        await ctx.send(embed=embed("\n".join(rows) or "No backups yet.", title="Your backups"))

    @commands.command()
    async def deletebackup(self, ctx, server_id: int):
        d = self.s.get("global", f"backup:{server_id}")
        if not d or d["owner"] != ctx.author.id:
            return await ctx.send(embed=embed("No such backup of yours."))
        self.s.delete("global", f"backup:{server_id}")
        await ctx.send(embed=embed("Deleted."))

    @commands.command()
    async def load(self, ctx, server_id: int = None):
        if not await self.owner_only(ctx):
            return
        server_id = server_id or ctx.guild.id
        d = self.s.get("global", f"backup:{server_id}")
        if not d or (d["owner"] != ctx.author.id and ctx.author.id not in self.bot.owner_ids):
            return await ctx.send(embed=embed("No backup of yours with that ID."))
        self.pending[ctx.guild.id] = (ctx.author.id, server_id, time.time())
        await ctx.send(embed=embed(f"⚠️ This will **delete every channel and role** here and rebuild from **{d['name']}**.\n"
                                   f"Type `{PREFIX}confirm` within 60s to proceed."))

    @commands.command()
    async def confirm(self, ctx):
        p = self.pending.pop(ctx.guild.id, None)
        if not p or p[0] != ctx.author.id or time.time() - p[2] > 60:
            return await ctx.send(embed=embed("Nothing pending (or it expired)."))
        data = self.s.get("global", f"backup:{p[1]}")
        author = ctx.author

        async def notify(ch):
            msg = embed("Restore finished. Roles are recreated but members must be re-assigned (or use `autorole` restore).")
            try:
                await (ch.send(embed=msg) if ch else author.send(embed=msg))
            except discord.HTTPException:
                pass

        await ctx.send(embed=embed("Restoring…"))
        await self.restore(ctx.guild, data, notify)

    # ---------- autorole ----------
    @commands.group(invoke_without_command=True)
    @perm("manage_roles")
    async def autorole(self, ctx):
        ids = self.s.get(ctx.guild.id, "autoroles", [])
        rest = self.s.get(ctx.guild.id, "restore_roles", False)
        await ctx.send(embed=embed(f"**Join roles:** {' '.join(f'<@&{i}>' for i in ids) or 'none'}\n"
                                   f"**Restore roles on rejoin:** {'on' if rest else 'off'}\n\n"
                                   f"`{PREFIX}autorole add @role` · `remove @role` · `restore`", title="Autorole"))

    @autorole.command(name="add")
    async def ar_add(self, ctx, role: discord.Role):
        ids = self.s.get(ctx.guild.id, "autoroles", [])
        if role.id not in ids:
            ids.append(role.id)
        self.s.set(ctx.guild.id, "autoroles", ids)
        await ctx.send(embed=embed(f"New members get {role.mention}."))

    @autorole.command(name="remove")
    async def ar_remove(self, ctx, role: discord.Role):
        self.s.set(ctx.guild.id, "autoroles", [i for i in self.s.get(ctx.guild.id, "autoroles", []) if i != role.id])
        await ctx.send(embed=embed(f"Removed {role.mention}."))

    @autorole.command(name="restore")
    async def ar_restore(self, ctx):
        v = not self.s.get(ctx.guild.id, "restore_roles", False)
        self.s.set(ctx.guild.id, "restore_roles", v)
        await ctx.send(embed=embed(f"Role restore on rejoin: {'on' if v else 'off'}."))

    @commands.Cog.listener()
    async def on_member_join(self, m):
        g = m.guild
        ids = list(self.s.get(g.id, "autoroles", []))
        if self.s.get(g.id, "restore_roles", False):
            ids += self.s.get(g.id, f"mroles:{m.id}", [])
        roles = [r for r in (g.get_role(i) for i in set(ids)) if r and r < g.me.top_role and not r.managed]
        if roles:
            try:
                await m.add_roles(*roles, reason="autorole")
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_member_remove(self, m):
        if self.s.get(m.guild.id, "restore_roles", False):
            self.s.set(m.guild.id, f"mroles:{m.id}", [r.id for r in m.roles if not r.is_default() and not r.managed])


async def setup(bot):
    await bot.add_cog(Backup(bot))

import time
import discord
from discord.ext import commands
from utils import *


class Config(commands.Cog):
    def __init__(self, bot):
        self.bot, self.s = bot, bot.store

    # generic helper for dict-style stores
    def d(self, ctx, key):
        return self.s.get(ctx.guild.id, key, {})

    # ---------- filter ----------
    @commands.group(invoke_without_command=True)
    @perm("manage_guild")
    async def filter(self, ctx):
        w = self.s.get(ctx.guild.id, "filter", [])
        await ctx.send(embed=embed("\n".join(f"`{x}`" for x in w) or f"None. Use `{PREFIX}filter add <word>`.", title="Blocked words"))

    @filter.command(name="add")
    async def f_add(self, ctx, *, word: str):
        w = self.s.get(ctx.guild.id, "filter", [])
        if word.lower() not in w:
            w.append(word.lower())
        self.s.set(ctx.guild.id, "filter", w)
        await ctx.send(embed=embed(f"Blocked `{word}`."))

    @filter.command(name="remove")
    async def f_remove(self, ctx, *, word: str):
        w = [x for x in self.s.get(ctx.guild.id, "filter", []) if x != word.lower()]
        self.s.set(ctx.guild.id, "filter", w)
        await ctx.send(embed=embed(f"Unblocked `{word}`."))

    # ---------- invoke ----------
    @commands.command()
    @perm("manage_guild")
    async def invoke(self, ctx, action: str, *, message: str = None):
        """,invoke ban <text> — placeholders {user} {mod} {reason} {server}. ,invoke ban off to reset."""
        inv = self.d(ctx, "invoke")
        if not message or message.lower() == "off":
            inv.pop(action, None)
            txt = f"Reset response for `{action}`."
        else:
            inv[action] = message
            txt = f"Custom response for `{action}` set."
        self.s.set(ctx.guild.id, "invoke", inv)
        await ctx.send(embed=embed(txt))

    # ---------- fakepermissions ----------
    @commands.command()
    @perm("administrator")
    async def fakepermissions(self, ctx, role: discord.Role = None, permission: str = None):
        fp = self.d(ctx, "fakeperms")
        if not role:
            txt = "\n".join(f"<@&{r}>: {', '.join(p)}" for r, p in fp.items()) or "None set."
            return await ctx.send(embed=embed(txt, title="Fake permissions"))
        if permission not in discord.Permissions.VALID_FLAGS:
            return await ctx.send(embed=embed("Unknown permission name (e.g. `ban_members`, `manage_messages`)."))
        lst = fp.setdefault(str(role.id), [])
        if permission in lst:
            lst.remove(permission)
            txt = f"{role.mention} no longer has `{permission}` for bot commands."
        else:
            lst.append(permission)
            txt = f"{role.mention} now has `{permission}` for bot commands."
        self.s.set(ctx.guild.id, "fakeperms", fp)
        await ctx.send(embed=embed(txt))

    # ---------- alias ----------
    @commands.group(invoke_without_command=True)
    @perm("manage_guild")
    async def alias(self, ctx):
        al = self.d(ctx, "aliases")
        await ctx.send(embed=embed("\n".join(f"`{PREFIX}{a}` → `{PREFIX}{c}`" for a, c in al.items()) or "None.", title="Aliases"))

    @alias.command(name="add")
    async def a_add(self, ctx, name: str, *, command: str):
        al = self.d(ctx, "aliases")
        al[name.lower()] = command
        self.s.set(ctx.guild.id, "aliases", al)
        await ctx.send(embed=embed(f"`{PREFIX}{name}` → `{PREFIX}{command}`"))

    @alias.command(name="remove")
    async def a_remove(self, ctx, name: str):
        al = self.d(ctx, "aliases")
        al.pop(name.lower(), None)
        self.s.set(ctx.guild.id, "aliases", al)
        await ctx.send(embed=embed(f"Removed alias `{name}`."))

    # ---------- reaction roles ----------
    @commands.group(invoke_without_command=True)
    @perm("manage_roles")
    async def reactionrole(self, ctx):
        rr = self.d(ctx, "rr")
        await ctx.send(embed=embed("\n".join(f"msg `{k.split(':',1)[0]}` {k.split(':',1)[1]} → <@&{v}>" for k, v in rr.items())
                                   or f"None. `{PREFIX}reactionrole add <message_id> <emoji> @role`", title="Reaction roles"))

    @reactionrole.command(name="add")
    async def rr_add(self, ctx, message_id: int, emoji: str, role: discord.Role):
        msg = await ctx.channel.fetch_message(message_id)
        await msg.add_reaction(emoji)
        rr = self.d(ctx, "rr")
        rr[f"{message_id}:{emoji}"] = role.id
        self.s.set(ctx.guild.id, "rr", rr)
        await ctx.send(embed=embed(f"{emoji} → {role.mention}"))

    @reactionrole.command(name="remove")
    async def rr_remove(self, ctx, message_id: int, emoji: str):
        rr = self.d(ctx, "rr")
        rr.pop(f"{message_id}:{emoji}", None)
        self.s.set(ctx.guild.id, "rr", rr)
        await ctx.send(embed=embed("Removed."))

    async def rr_handle(self, payload, add):
        if not payload.guild_id or payload.user_id == self.bot.user.id:
            return
        rid = self.s.get(payload.guild_id, "rr", {}).get(f"{payload.message_id}:{payload.emoji}")
        g = self.bot.get_guild(payload.guild_id)
        role = g.get_role(rid) if rid and g else None
        m = g.get_member(payload.user_id) if g else None
        if role and m:
            try:
                await (m.add_roles(role) if add else m.remove_roles(role))
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, p):
        await self.rr_handle(p, True)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, p):
        await self.rr_handle(p, False)

    # ---------- autoreact / autoresponder ----------
    async def pairs(self, ctx, key, sub, trigger, value):
        data = self.d(ctx, key)
        if sub == "add" and trigger and value:
            data[trigger.lower()] = value
            txt = f"`{trigger}` → {value}"
        elif sub == "remove" and trigger:
            data.pop(trigger.lower(), None)
            txt = f"Removed `{trigger}`."
        else:
            return await ctx.send(embed=embed("\n".join(f"`{k}` → {v}" for k, v in data.items()) or
                                              f"None. `{PREFIX}{key} add <trigger> <value>`"))
        self.s.set(ctx.guild.id, key, data)
        await ctx.send(embed=embed(txt))

    @commands.command()
    @perm("manage_guild")
    async def autoreact(self, ctx, sub: str = "list", trigger: str = None, emoji: str = None):
        await self.pairs(ctx, "autoreact", sub, trigger, emoji)

    @commands.command()
    @perm("manage_guild")
    async def autoresponder(self, ctx, sub: str = "list", trigger: str = None, *, response: str = None):
        await self.pairs(ctx, "autoresponder", sub, trigger, response)

    @commands.Cog.listener()
    async def on_message(self, m):
        if m.author.bot or not m.guild:
            return
        g, low = m.guild.id, m.content.lower()
        if m.content.startswith(PREFIX):
            return
        if not has_perm(self.bot, m.author, "manage_messages"):
            if any(w in low for w in self.s.get(g, "filter", [])):
                try:
                    await m.delete()
                    await m.channel.send(f"{m.author.mention} that word isn't allowed.", delete_after=4)
                except discord.HTTPException:
                    pass
                return
        for t, e in self.s.get(g, "autoreact", {}).items():
            if t in low:
                try:
                    await m.add_reaction(e)
                except discord.HTTPException:
                    pass
        for t, r in self.s.get(g, "autoresponder", {}).items():
            if t in low:
                await m.channel.send(r)
                break

    # ---------- welcome / pingonjoin ----------
    @commands.group(invoke_without_command=True)
    @perm("manage_guild")
    async def welcome(self, ctx):
        w = self.s.get(ctx.guild.id, "welcome", {})
        chan = "<#%s>" % w["channel"] if w.get("channel") else "not set"
        msg = w.get("message", "Welcome {user} to {server}!")
        await ctx.send(embed=embed(
            "**Channel:** " + chan + "\n**Message:** " + msg + "\n\n"
            f"`{PREFIX}welcome channel #ch` · `{PREFIX}welcome message <text>` · `{PREFIX}welcome off` · `{PREFIX}welcome test`\n"
            "Placeholders: {user} {name} {server} {count}", title="Welcome"))

    @welcome.command(name="channel")
    async def w_channel(self, ctx, channel: discord.TextChannel):
        w = self.s.get(ctx.guild.id, "welcome", {})
        w["channel"] = channel.id
        self.s.set(ctx.guild.id, "welcome", w)
        await ctx.send(embed=embed(f"Welcome messages go to {channel.mention}."))

    @welcome.command(name="message")
    async def w_message(self, ctx, *, text: str):
        w = self.s.get(ctx.guild.id, "welcome", {})
        w["message"] = text
        self.s.set(ctx.guild.id, "welcome", w)
        await ctx.send(embed=embed("Welcome message updated."))

    @welcome.command(name="off")
    async def w_off(self, ctx):
        w = self.s.get(ctx.guild.id, "welcome", {})
        w.pop("channel", None)
        self.s.set(ctx.guild.id, "welcome", w)
        await ctx.send(embed=embed("Welcome messages off."))

    async def send_welcome(self, m):
        w = self.s.get(m.guild.id, "welcome", {})
        ch = m.guild.get_channel(w.get("channel", 0))
        if ch:
            t = w.get("message", "Welcome {user} to {server}!")
            for k, v in {"{user}": m.mention, "{name}": m.display_name, "{server}": m.guild.name, "{count}": str(m.guild.member_count)}.items():
                t = t.replace(k, v)
            await ch.send(t)

    @welcome.command(name="test")
    async def w_test(self, ctx):
        await self.send_welcome(ctx.author)

    @commands.command()
    @perm("manage_guild")
    async def pingonjoin(self, ctx, channel: discord.TextChannel = None, duration: str = None):
        """,pingonjoin [#channel] [duration like 1d/7d] — toggles; with a duration it auto-expires."""
        ch = channel or ctx.channel
        pj = self.s.get(ctx.guild.id, "pingonjoin", {})
        if isinstance(pj, list):
            pj = {str(i): 0 for i in pj}
        if str(ch.id) in pj and not duration:
            pj.pop(str(ch.id))
            txt = f"Ping-on-join off for {ch.mention}."
        else:
            secs = parse_duration(duration) if duration else 0
            if duration and not secs:
                return await ctx.send(embed=embed("Duration like `1d`, `7d`, `4w`."))
            pj[str(ch.id)] = int(time.time() + secs) if secs else 0
            txt = f"New members will be pinged in {ch.mention}" + (f" until <t:{pj[str(ch.id)]}:f>." if secs else ".")
        self.s.set(ctx.guild.id, "pingonjoin", pj)
        await ctx.send(embed=embed(txt))

    @commands.Cog.listener()
    async def on_member_join(self, m):
        try:
            await self.send_welcome(m)
            pj = self.s.get(m.guild.id, "pingonjoin", {})
            if isinstance(pj, list):
                pj = {str(i): 0 for i in pj}
            for cid, exp in list(pj.items()):
                if exp and exp < time.time():
                    pj.pop(cid)
                    self.s.set(m.guild.id, "pingonjoin", pj)
                    continue
                ch = m.guild.get_channel(int(cid))
                if ch:
                    await ch.send(m.mention, delete_after=2)
        except discord.HTTPException:
            pass

    # ---------- enable / disable commands ----------
    @commands.command()
    @perm("manage_guild")
    async def disablecommand(self, ctx, *, command: str):
        cmd = self.bot.get_command(command)
        if not cmd:
            return await ctx.send(embed=embed("No such command."))
        if (cmd.root_parent or cmd).name in ("disablecommand", "enablecommand"):
            return await ctx.send(embed=embed("Can't disable that one."))
        off = self.s.get(ctx.guild.id, "disabled", [])
        if cmd.qualified_name not in off:
            off.append(cmd.qualified_name)
        self.s.set(ctx.guild.id, "disabled", off)
        await ctx.send(embed=embed(f"Disabled `{cmd.qualified_name}`."))

    @commands.command()
    @perm("manage_guild")
    async def enablecommand(self, ctx, *, command: str):
        cmd = self.bot.get_command(command)
        name = cmd.qualified_name if cmd else command
        off = [x for x in self.s.get(ctx.guild.id, "disabled", []) if x != name]
        self.s.set(ctx.guild.id, "disabled", off)
        await ctx.send(embed=embed(f"Enabled `{name}`."))


async def setup(bot):
    await bot.add_cog(Config(bot))

from discord.ext import commands
from utils import embed

SOCIALS = {
    "instagram": ("Instagram", "https://instagram.com/{}"),
    "roblox": ("Roblox", "https://www.roblox.com/user.aspx?username={}"),
    "tiktok": ("TikTok", "https://tiktok.com/@{}"),
    "twitter": ("X / Twitter", "https://x.com/{}"),
    "youtube": ("YouTube", "https://youtube.com/@{}"),
    "twitch": ("Twitch", "https://twitch.tv/{}"),
    "snapchat": ("Snapchat", "https://snapchat.com/add/{}"),
    "github": ("GitHub", "https://github.com/{}"),
    "soundcloud": ("SoundCloud", "https://soundcloud.com/{}"),
    "pinterest": ("Pinterest", "https://pinterest.com/{}"),
}


def make(name, label, tpl):
    async def cb(ctx, *, username: str):
        u = username.strip().lstrip("@").replace(" ", "")
        await ctx.send(embed=embed(f"[{label} — {u}]({tpl.format(u)})"))
    return commands.Command(cb, name=name, help=f"{label} profile")


async def setup(bot):
    for n, (label, tpl) in SOCIALS.items():
        bot.add_command(make(n, label, tpl))


import time
from datetime import timedelta
import discord
from discord.ext import commands
from utils import *

ROLES = {
    "mute": ("Muted", dict(send_messages=False, add_reactions=False, speak=False, send_messages_in_threads=False,
                           create_public_threads=False, create_private_threads=False)),
    "imagemute": ("Image Muted", dict(attach_files=False, embed_links=False)),
    "reactionmute": ("Reaction Muted", dict(add_reactions=False)),
    "jail": ("Jailed", dict(view_channel=False)),
}


class Moderation(commands.Cog):
    def __init__(self, bot):
        self.bot, self.s = bot, bot.store

    def role(self, g, key):
        rid = self.s.get(g.id, "mr:" + key)
        return g.get_role(rid) if rid else None

    # ---------- bans / kicks ----------
    @commands.command()
    @perm("ban_members")
    async def ban(self, ctx, user: discord.User, *, reason="No reason"):
        m = ctx.guild.get_member(user.id)
        if m and not outranks(ctx, m):
            return await ctx.send(embed=embed("You can't ban that member."))
        await ctx.guild.ban(user, reason=f"{ctx.author}: {reason}")
        log_mod(self.bot, ctx.guild, user.id, ctx.author.id, "ban", reason)
        await done(ctx, "ban", user, f"Banned {user.mention}.", reason)

    @commands.command()
    @perm("ban_members")
    async def unban(self, ctx, user: discord.User, *, reason="No reason"):
        await ctx.guild.unban(user, reason=f"{ctx.author}: {reason}")
        await done(ctx, "unban", user, f"Unbanned {user.mention}.", reason)

    @commands.command()
    @perm("administrator")
    async def unbanall(self, ctx):
        hb, n = self.s.get(ctx.guild.id, "hardbans", []), 0
        async for e in ctx.guild.bans(limit=None):
            if e.user.id in hb:
                continue
            try:
                await ctx.guild.unban(e.user)
                n += 1
            except discord.HTTPException:
                pass
        await ctx.send(embed=embed(f"Unbanned {n} users."))

    @commands.command()
    @perm("ban_members")
    async def hardban(self, ctx, user: discord.User, *, reason="No reason"):
        m = ctx.guild.get_member(user.id)
        if m and not outranks(ctx, m):
            return await ctx.send(embed=embed("You can't ban that member."))
        hb = self.s.get(ctx.guild.id, "hardbans", [])
        if user.id not in hb:
            hb.append(user.id)
            self.s.set(ctx.guild.id, "hardbans", hb)
        await ctx.guild.ban(user, reason=f"HARDBAN {ctx.author}: {reason}")
        log_mod(self.bot, ctx.guild, user.id, ctx.author.id, "hardban", reason)
        await ctx.send(embed=embed(f"Hardbanned {user.mention}. They'll be re-banned if unbanned or rejoined."))

    @commands.command()
    @perm("ban_members")
    async def unhardban(self, ctx, user: discord.User):
        hb = [i for i in self.s.get(ctx.guild.id, "hardbans", []) if i != user.id]
        self.s.set(ctx.guild.id, "hardbans", hb)
        try:
            await ctx.guild.unban(user)
        except discord.NotFound:
            pass
        await ctx.send(embed=embed(f"Removed hardban for {user.mention}."))

    @commands.Cog.listener()
    async def on_member_unban(self, guild, user):
        if user.id in self.s.get(guild.id, "hardbans", []):
            try:
                await guild.ban(user, reason="Hardban enforced")
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_member_join(self, m):
        if m.id in self.s.get(m.guild.id, "hardbans", []):
            try:
                await m.guild.ban(m, reason="Hardban enforced")
            except discord.HTTPException:
                pass

    @commands.command()
    @perm("kick_members")
    async def kick(self, ctx, member: discord.Member, *, reason="No reason"):
        if not outranks(ctx, member):
            return await ctx.send(embed=embed("You can't kick that member."))
        await member.kick(reason=f"{ctx.author}: {reason}")
        log_mod(self.bot, ctx.guild, member.id, ctx.author.id, "kick", reason)
        await done(ctx, "kick", member, f"Kicked {member}.", reason)

    @commands.command()
    @perm("manage_roles")
    async def accept(self, ctx, member: discord.Member):
        """Give a pending member the ,autorole join roles (bots can't bypass Discord's rules screening itself)."""
        roles = [r for r in (ctx.guild.get_role(i) for i in self.s.get(ctx.guild.id, "autoroles", [])) if r]
        if roles:
            await member.add_roles(*roles)
        await ctx.send(embed=embed(f"Accepted {member.mention}."))

    # ---------- role-based restrictions ----------
    async def apply(self, ctx, member, key, add, action, reason):
        role = self.role(ctx.guild, key)
        if not role:
            return await ctx.send(embed=embed(f"Run `{PREFIX}setupmute` first."))
        if not outranks(ctx, member):
            return await ctx.send(embed=embed("You can't do that to this member."))
        if add:
            await member.add_roles(role, reason=f"{ctx.author}: {reason}")
            log_mod(self.bot, ctx.guild, member.id, ctx.author.id, action, reason)
        else:
            await member.remove_roles(role, reason=f"{ctx.author}: {reason}")
        await done(ctx, action, member, f"{action.title()} {member.mention}.", reason)

    @commands.command()
    @perm("manage_roles")
    async def setupmute(self, ctx):
        g = ctx.guild
        msg = await ctx.send(embed=embed("Setting up mute roles, this can take a minute…"))
        for key, (name, ow) in ROLES.items():
            role = self.role(g, key)
            if not role:
                role = await g.create_role(name=name, reason="setupmute")
                self.s.set(g.id, "mr:" + key, role.id)
            for ch in g.channels:
                try:
                    await ch.set_permissions(role, overwrite=PO(**ow))
                except discord.HTTPException:
                    pass
        jr = self.role(g, "jail")
        jc = discord.utils.get(g.text_channels, name="jail")
        if not jc:
            jc = await g.create_text_channel("jail", overwrites={g.default_role: PO(view_channel=False)})
        await jc.set_permissions(jr, overwrite=PO(view_channel=True, send_messages=True))
        await msg.edit(embed=embed("Done. Created Muted, Image Muted, Reaction Muted, Jailed and #jail."))

    @commands.Cog.listener()
    async def on_guild_channel_create(self, ch):
        for key, (_, ow) in ROLES.items():
            role = self.role(ch.guild, key)
            if role:
                try:
                    await ch.set_permissions(role, overwrite=PO(**ow))
                except discord.HTTPException:
                    pass

    @commands.command()
    @perm("manage_roles")
    async def mute(self, ctx, member: discord.Member, *, reason="No reason"):
        await self.apply(ctx, member, "mute", True, "mute", reason)

    @commands.command()
    @perm("manage_roles")
    async def unmute(self, ctx, member: discord.Member):
        await self.apply(ctx, member, "mute", False, "unmute", "")

    @commands.command()
    @perm("manage_roles")
    async def imagemute(self, ctx, member: discord.Member, *, reason="No reason"):
        await self.apply(ctx, member, "imagemute", True, "imagemute", reason)

    @commands.command()
    @perm("manage_roles")
    async def imageunmute(self, ctx, member: discord.Member):
        await self.apply(ctx, member, "imagemute", False, "imageunmute", "")

    @commands.command()
    @perm("manage_roles")
    async def reactionmute(self, ctx, member: discord.Member, *, reason="No reason"):
        await self.apply(ctx, member, "reactionmute", True, "reactionmute", reason)

    @commands.command()
    @perm("manage_roles")
    async def reactionunmute(self, ctx, member: discord.Member):
        await self.apply(ctx, member, "reactionmute", False, "reactionunmute", "")

    @commands.command()
    @perm("manage_roles")
    async def jail(self, ctx, member: discord.Member, *, reason="No reason"):
        role = self.role(ctx.guild, "jail")
        if not role:
            return await ctx.send(embed=embed(f"Run `{PREFIX}setupmute` first."))
        if not outranks(ctx, member):
            return await ctx.send(embed=embed("You can't jail that member."))
        jailed = self.s.get(ctx.guild.id, "jailed", {})
        if str(member.id) not in jailed:
            jailed[str(member.id)] = [r.id for r in member.roles if not r.is_default() and not r.managed]
            self.s.set(ctx.guild.id, "jailed", jailed)
        keep = [r for r in member.roles if r.managed]
        await member.edit(roles=keep + [role], reason=f"{ctx.author}: {reason}")
        log_mod(self.bot, ctx.guild, member.id, ctx.author.id, "jail", reason)
        await done(ctx, "jail", member, f"Jailed {member.mention}.", reason)

    @commands.command()
    @perm("manage_roles")
    async def unjail(self, ctx, member: discord.Member):
        role = self.role(ctx.guild, "jail")
        jailed = self.s.get(ctx.guild.id, "jailed", {})
        ids = jailed.pop(str(member.id), [])
        self.s.set(ctx.guild.id, "jailed", jailed)
        roles = [r for r in (ctx.guild.get_role(i) for i in ids) if r and r < ctx.guild.me.top_role]
        keep = [r for r in member.roles if r != role]
        await member.edit(roles=list({*keep, *roles}), reason=f"{ctx.author}: unjail")
        await done(ctx, "unjail", member, f"Released {member.mention}.")

    @commands.command()
    @perm("moderate_members")
    async def timeout(self, ctx, member: discord.Member, duration: str = "10m", *, reason="No reason"):
        secs = parse_duration(duration)
        if not secs:
            return await ctx.send(embed=embed("Duration like `30s`, `10m`, `2h`, `1d`."))
        if not outranks(ctx, member):
            return await ctx.send(embed=embed("You can't time out that member."))
        await member.timeout(timedelta(seconds=min(secs, 28 * 86400)), reason=f"{ctx.author}: {reason}")
        log_mod(self.bot, ctx.guild, member.id, ctx.author.id, "timeout", reason)
        await done(ctx, "timeout", member, f"Timed out {member.mention} for {duration}.", reason)

    @commands.command()
    @perm("moderate_members")
    async def untimeout(self, ctx, member: discord.Member):
        await member.timeout(None)
        await done(ctx, "untimeout", member, f"Ended timeout for {member.mention}.")

    # ---------- picture perms ----------
    @commands.command()
    @perm("manage_channels")
    async def pic(self, ctx, member: discord.Member):
        await ctx.channel.set_permissions(member, attach_files=True, embed_links=True)
        await ctx.send(embed=embed(f"{member.mention} can post pictures here."))

    @commands.command()
    @perm("manage_channels")
    async def unpic(self, ctx, member: discord.Member):
        await ctx.channel.set_permissions(member, attach_files=None, embed_links=None)
        await ctx.send(embed=embed(f"Removed picture override for {member.mention}."))

    @commands.command()
    @perm("manage_channels")
    async def picbl(self, ctx):
        await ctx.channel.set_permissions(ctx.guild.default_role, attach_files=False, embed_links=False)
        await ctx.send(embed=embed("Pictures locked in this channel."))

    @commands.command()
    @perm("manage_channels")
    async def unpicbl(self, ctx):
        await ctx.channel.set_permissions(ctx.guild.default_role, attach_files=None, embed_links=None)
        await ctx.send(embed=embed("Pictures unlocked in this channel."))

    # ---------- warnings ----------
    @commands.command()
    @perm("moderate_members")
    async def warn(self, ctx, member: discord.Member, *, reason="No reason"):
        k = f"warns:{member.id}"
        w = self.s.get(ctx.guild.id, k, [])
        w.append({"by": ctx.author.id, "r": reason, "t": int(time.time())})
        self.s.set(ctx.guild.id, k, w)
        log_mod(self.bot, ctx.guild, member.id, ctx.author.id, "warn", reason)
        await done(ctx, "warn", member, f"Warned {member.mention} ({len(w)} total).", reason)

    @commands.command()
    @perm("moderate_members")
    async def warnings(self, ctx, member: discord.Member):
        w = self.s.get(ctx.guild.id, f"warns:{member.id}", [])
        txt = "\n".join(f"`{i+1}.` <t:{x['t']}:d> by <@{x['by']}> — {x['r']}" for i, x in enumerate(w[-15:])) or "No warnings."
        await ctx.send(embed=embed(txt, title=f"Warnings for {member}"))

    @commands.command()
    @perm("moderate_members")
    async def clearwarnings(self, ctx, member: discord.Member):
        self.s.delete(ctx.guild.id, f"warns:{member.id}")
        await ctx.send(embed=embed(f"Cleared warnings for {member.mention}."))

    # ---------- strip ----------
    async def do_strip(self, member):
        rs = [r for r in dangerous_roles(member) if r < member.guild.me.top_role]
        if rs:
            k = f"stripped:{member.id}"
            saved = set(self.s.get(member.guild.id, k, [])) | {r.id for r in rs}
            self.s.set(member.guild.id, k, sorted(saved))
            await member.remove_roles(*rs, reason="strip")
        return rs

    @commands.command()
    @perm("manage_roles")
    async def restoreroles(self, ctx, member: discord.Member):
        """Give back roles removed by ,strip / autostrip / VC God strip."""
        k = f"stripped:{member.id}"
        roles = [r for r in (ctx.guild.get_role(i) for i in self.s.get(ctx.guild.id, k, []))
                 if r and r < ctx.guild.me.top_role and outranks(ctx, r)]
        if not roles:
            return await ctx.send(embed=embed("Nothing to restore (or those roles are above you)."))
        await member.add_roles(*roles, reason=f"restoreroles by {ctx.author}")
        self.s.delete(ctx.guild.id, k)
        await ctx.send(embed=embed(f"Restored {' '.join(r.mention for r in roles)} to {member.mention}."))

    @commands.command()
    @perm("manage_roles")
    async def strip(self, ctx, member: discord.Member):
        if not outranks(ctx, member):
            return await ctx.send(embed=embed("You can't strip that member."))
        rs = await self.do_strip(member)
        log_mod(self.bot, ctx.guild, member.id, ctx.author.id, "strip", "")
        await ctx.send(embed=embed(f"Stripped {len(rs)} staff role(s) from {member.mention}."))

    @commands.command()
    @perm("administrator")
    async def autostrip(self, ctx, member: discord.Member):
        """Toggle: strip now, and strip anyone who gives them admin/staff roles later."""
        lst = self.s.get(ctx.guild.id, "autostrip", [])
        if member.id in lst:
            lst.remove(member.id)
            txt = f"Autostrip off for {member.mention}."
        else:
            lst.append(member.id)
            await self.do_strip(member)
            txt = f"Autostrip on for {member.mention}. Stripped now; anyone who roles them gets stripped too."
        self.s.set(ctx.guild.id, "autostrip", lst)
        await ctx.send(embed=embed(txt))

    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry):
        if entry.action != discord.AuditLogAction.member_role_update:
            return
        g, tgt, actor = entry.guild, entry.target, entry.user
        add = getattr(entry.after, "roles", None) or []
        rem = getattr(entry.before, "roles", None) or []
        rh = self.s.get(g.id, "rh", [])
        rh.append({"t": int(time.time()), "by": actor.id if actor else 0, "to": getattr(tgt, "id", 0),
                   "add": [getattr(r, "name", str(r.id)) for r in add], "rem": [getattr(r, "name", str(r.id)) for r in rem]})
        self.s.set(g.id, "rh", rh[-300:])
        if getattr(tgt, "id", 0) in self.s.get(g.id, "autostrip", []) and any(
                (gr := g.get_role(r.id)) and dangerous(gr.permissions) for r in add):
            try:
                m = g.get_member(tgt.id)
                if m:
                    await self.do_strip(m)
                if actor and actor.id not in (g.owner_id, self.bot.user.id) and actor.id not in self.bot.owner_ids:
                    am = g.get_member(actor.id)
                    if am:
                        await self.do_strip(am)
            except discord.HTTPException:
                pass

    # ---------- stats / history ----------
    @commands.command()
    @perm("moderate_members")
    async def modstats(self, ctx):
        st = self.s.get(ctx.guild.id, "modstats", {})
        rows = sorted(st.items(), key=lambda kv: -sum(kv[1].values()))[:15]
        txt = "\n".join(f"<@{uid}> — " + ", ".join(f"{a} {n}" for a, n in d.items()) for uid, d in rows) or "Nothing yet."
        await ctx.send(embed=embed(txt, title="Moderator totals"))

    @commands.command()
    @perm("moderate_members")
    async def modhistory(self, ctx, user: discord.User):
        h = self.s.get(ctx.guild.id, f"mh:{user.id}", [])[-15:]
        txt = "\n".join(f"<t:{x['t']}:d> **{x['a']}** by <@{x['m']}> — {x['r'] or '-'}" for x in h) or "Clean record."
        await ctx.send(embed=embed(txt, title=f"History for {user}"))

    @commands.command()
    @perm("manage_roles")
    async def rolehistory(self, ctx, user: discord.User = None):
        rh = self.s.get(ctx.guild.id, "rh", [])
        if user:
            rh = [x for x in rh if x["to"] == user.id]
        lines = []
        for x in rh[-15:]:
            ch = " ".join([f"+{n}" for n in x["add"]] + [f"-{n}" for n in x["rem"]])
            lines.append(f"<t:{x['t']}:t> <@{x['by']}> → <@{x['to']}>: {ch}")
        await ctx.send(embed=embed("\n".join(lines) or "No role changes logged yet.", title="Role history"))


async def setup(bot):
    await bot.add_cog(Moderation(bot))

import discord
from discord.ext import commands
from utils import *

SHOP = """**VC ROLES**
Vc Shield — $25
Vc Premium — $50
Vc Perm+ — $50
Vc Perms++ — $125
Vc Boss — $150
VC God — $500

**PERM ROLES / DISPLAYS**
Bot Admin — $50
Custom Role (anything) — $150
Full Admin — $500
Top Display + Admin — $750
Top Custom Display + Admin — $1000

**OTHER**
Strip (remove roles) — $50 non-admins · $100 admins
Restore Roles — $50 non-admins · $100 admins
Ban Anyone — $75 non-admins · $150 admins
Unban — $50 non-admins · $100 admins

**PROMOS**
1 Day — $100 (x1 @everyone)
3 Days — $175 (x1 @everyone + ping on join)
7 Days — $275 (x1 @everyone + ping on join)
1 Month — $600 (x2 @everyone + ping on join)

**ADD-ONS**
1x ping on join — $30
1x @here — $25
1x @everyone — $50"""


async def owner_only(ctx):
    if ctx.author.id in (ctx.guild.owner_id, *ctx.bot.owner_ids):
        return True
    raise commands.MissingPermissions(["server owner"])


class Shop(commands.Cog):
    def __init__(self, bot):
        self.bot, self.s = bot, bot.store

    @commands.command()
    async def shop(self, ctx):
        await ctx.send(embed=embed(SHOP, title=BRAND, color=GREY))

    async def make_role(self, ctx, member, name, color, admin, top):
        g = ctx.guild
        role = await g.create_role(name=name[:100], colour=color or discord.Colour.default(), hoist=top,
                                   permissions=discord.Permissions(administrator=True) if admin else discord.Permissions.none(),
                                   reason=f"grant by {ctx.author}")
        if top:
            try:
                await role.edit(position=max(1, g.me.top_role.position - 1))
            except discord.HTTPException:
                pass
        await member.add_roles(role)
        await ctx.send(embed=embed(f"Gave {role.mention} to {member.mention}."))

    @commands.group(invoke_without_command=True)
    @commands.check(owner_only)
    async def grant(self, ctx):
        await ctx.send(embed=embed("\n".join(f"`{PREFIX}grant {c}`" for c in [
            "botadmin @u", "customrole @u <name> [color]", "fulladmin @u", "topdisplay @u [name]", "topcustom @u <name> [color]"])))

    @grant.command()
    async def botadmin(self, ctx, member: discord.Member):
        lst = self.s.get(ctx.guild.id, "bot_admins", [])
        if member.id not in lst:
            lst.append(member.id)
        self.s.set(ctx.guild.id, "bot_admins", lst)
        await ctx.send(embed=embed(f"{member.mention} is now a bot admin (full bot-command access)."))

    @grant.command()
    async def customrole(self, ctx, member: discord.Member, name: str, color: discord.Colour = None):
        await self.make_role(ctx, member, name, color, False, False)

    @grant.command()
    async def fulladmin(self, ctx, member: discord.Member):
        rid = self.s.get(ctx.guild.id, "role:fulladmin")
        role = ctx.guild.get_role(rid) if rid else None
        if not role:
            role = await ctx.guild.create_role(name="Full Admin", permissions=discord.Permissions(administrator=True))
            self.s.set(ctx.guild.id, "role:fulladmin", role.id)
        await member.add_roles(role)
        await ctx.send(embed=embed(f"Gave {role.mention} to {member.mention}."))

    @grant.command()
    async def topdisplay(self, ctx, member: discord.Member, name: str = None):
        await self.make_role(ctx, member, name or member.display_name, None, True, True)

    @grant.command()
    async def topcustom(self, ctx, member: discord.Member, name: str, color: discord.Colour = None):
        await self.make_role(ctx, member, name, color, True, True)

    @commands.group(invoke_without_command=True)
    @commands.check(owner_only)
    async def revoke(self, ctx):
        await ctx.send(embed=embed(f"`{PREFIX}revoke botadmin @u` · `{PREFIX}revoke role @u @role`"))

    @revoke.command(name="botadmin")
    async def r_botadmin(self, ctx, member: discord.Member):
        self.s.set(ctx.guild.id, "bot_admins", [i for i in self.s.get(ctx.guild.id, "bot_admins", []) if i != member.id])
        await ctx.send(embed=embed(f"{member.mention} is no longer a bot admin."))

    @revoke.command(name="role")
    async def r_role(self, ctx, member: discord.Member, role: discord.Role):
        await member.remove_roles(role)
        await ctx.send(embed=embed(f"Removed {role.mention} from {member.mention}."))

    @commands.group(invoke_without_command=True)
    @perm("mention_everyone")
    async def promo(self, ctx):
        await ctx.send(embed=embed(f"`{PREFIX}promo post #channel everyone|here|none <text>`\n"
                                   f"Ping-on-join with expiry: `{PREFIX}pingonjoin #channel 7d`"))

    @promo.command(name="post")
    async def p_post(self, ctx, channel: discord.TextChannel, ping: str, *, text: str):
        ping = ping.lower()
        if ping not in ("everyone", "here", "none"):
            return await ctx.send(embed=embed("Ping must be `everyone`, `here` or `none`."))
        content = {"everyone": "@everyone ", "here": "@here ", "none": ""}[ping] + text
        await channel.send(content, allowed_mentions=discord.AllowedMentions(everyone=True))
        await ctx.send(embed=embed(f"Posted in {channel.mention}."))


async def setup(bot):
    await bot.add_cog(Shop(bot))

import colorsys, os, random, time
from typing import Union
import discord
from discord.ext import commands, tasks
from utils import *

# only three VC roles (no colour)
TIERS = {"premium": ("vc premium", 0), "boss": ("vc boss", 0), "god": ("vc god", 0)}
BOSS_RED = 0xE74C3C
BANNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "god_banner.gif")
PANEL_MORE = [("vc nuke", "Nuke the call"), ("vc strip @user", "Strip roles"), ("vc silence", "Mute the call"),
              ("vc block", "Block vc cmds"), ("vc raid", "Dump your call"), ("vc summon 1-5", "Pull people in"),
              ("vc unstrike @user", "End a strip"), ("antidrag on", "Drags put you back")]
HELP = {
    "premium": {"name": "VC Premium",
                "perks": ["Bypass VCs", "Can't get kicked — if someone drags you out of a call, I put you back"],
                "cmds": [("antidrag on", "Drags put you back"), ("vc claim", "Claim a VC"), ("vc lock", "Lock your VC"),
                         ("vc limit 5", "Set a user limit"), ("vc rename name", "Rename your VC")]},
    "boss": {"name": "VC Boss",
             "perks": ["Everything in VC Premium", "Can't be muted or deafened", "Timeouts get undone automatically",
                       "Ban anyone out of calls, even if you don't own it", "Stuck 2 people to your call",
                       "Force 1 person to follow you around", "Steal calls"],
             "cmds": [("vc ban @user", "Ban from any call"), ("vc kick @user", "Kick from any call"),
                      ("vc steal [@user]", "Take any call / pull someone in"), ("vc follow @user", "Force follow 1 user"),
                      ("vc stuck @user", "Keep 2 users"), ("vc mute @user", "Mute in your VC"), ("vc drag @user", "Move a member"),
                      ("bosson", "Show red + rainbow"), ("bossoff", "Hide red + rainbow"), ("antidrag on", "Drags put you back")]},
    "god": {"name": "VC God",
            "perks": ["Everything in VC Boss", "Unlimited stuck and follow", "Strip owners/admins from roles",
                      "Nuke VCs", "Mute the whole call while only you talk"],
            "cmds": None},  # filled with PANEL_MORE below
}
DEFAULT_G = {"silence": False, "god": False, "stuck": False, "marked": [], "all": False,
             "block": False, "anti": False, "silenced": []}
PRICES = ("**VC Premium — $50**\nBypass VCs + can't get kicked\n\n"
          "**VC Boss — $150**\nIncludes Premium + can't be muted/deafened\nBan anyone out of calls (even if you don't own it) · "
          "Auto-undoes timeouts · Stuck people to your call · Force follow · Steal calls\n\n"
          "**VC God — $500**\nUnlimited everything · Stuck forever · Strip owners/admins from roles · "
          "Nuke VCs · Mute the whole call while only you talk")


HELP["god"]["cmds"] = PANEL_MORE


async def vc_not_blocked(ctx):
    """A VC God can ,vc block so other people in their call can't use ,vc commands."""
    cog = ctx.bot.get_cog("Voice")
    v = ctx.author.voice
    if cog and v and v.channel and not is_staff(ctx.bot, ctx.author):
        for m in v.channel.members:
            if m.id != ctx.author.id and "god" in cog.tiers(m) and cog.gst(ctx.guild.id, m.id)["block"]:
                raise commands.UserInputError("A VC God has blocked VC commands in this call.")
    return True


class GodPanel(discord.ui.View):
    def __init__(self, cog, member):
        super().__init__(timeout=900)
        self.cog, self.gid, self.mid = cog, member.guild.id, member.id
        self.sync()

    def cur(self):
        return self.cog.bot.get_guild(self.gid).get_member(self.mid)

    def sync(self):
        m = self.cur()
        st = self.cog.gst(self.gid, self.mid)
        for b, k in ((self.silence_btn, "silence"), (self.god_btn, "god"), (self.stuck_btn, "stuck")):
            b.style = discord.ButtonStyle.success if st[k] else discord.ButtonStyle.secondary
        opts = [discord.SelectOption(label="Everyone in this call", value="all", default=st["all"])]
        ch = m.voice.channel if m and m.voice else None
        for x in (ch.members if ch else []):
            if x.id != self.mid and not x.bot and len(opts) < 25:
                opts.append(discord.SelectOption(label=x.display_name[:100], value=str(x.id), default=x.id in st["marked"]))
        self.mark.options = opts
        self.mark.max_values = len(opts)

    async def interaction_check(self, interaction):
        if interaction.user.id != self.mid:
            await interaction.response.send_message("This isn't your panel.", ephemeral=True)
            return False
        return True

    async def update(self, interaction):
        self.sync()
        await interaction.response.edit_message(embed=self.cog.panel_embed(self.cur()), view=self)

    @discord.ui.button(label="Silence", style=discord.ButtonStyle.secondary, row=0)
    async def silence_btn(self, interaction, button):
        await self.cog.toggle_silence(self.cur())
        await self.update(interaction)

    @discord.ui.button(label="God mode", style=discord.ButtonStyle.secondary, row=0)
    async def god_btn(self, interaction, button):
        st = self.cog.gst(self.gid, self.mid)
        st["god"] = not st["god"]
        self.cog.gsave(self.gid, self.mid, st)
        await self.update(interaction)

    @discord.ui.button(label="Stuck", style=discord.ButtonStyle.secondary, row=0)
    async def stuck_btn(self, interaction, button):
        st = self.cog.gst(self.gid, self.mid)
        st["stuck"] = not st["stuck"]
        self.cog.gsave(self.gid, self.mid, st)
        await self.cog.sync_stuck(self.cur())
        await self.update(interaction)

    @discord.ui.button(label="Nuke", emoji="⚠️", style=discord.ButtonStyle.danger, row=0)
    async def nuke_btn(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(await self.cog.do_nuke(self.cur()), ephemeral=True)

    @discord.ui.select(placeholder="Mark someone · or everyone in this call", min_values=0, max_values=1, row=1,
                       options=[discord.SelectOption(label="Everyone in this call", value="all")])
    async def mark(self, interaction, select):
        st = self.cog.gst(self.gid, self.mid)
        vals = select.values
        if "all" in vals:
            st["all"], st["marked"] = True, []
        else:
            st["all"], st["marked"] = False, [int(v) for v in vals]
        self.cog.gsave(self.gid, self.mid, st)
        await self.cog.after_mark(self.cur())
        await self.update(interaction)


class Voice(commands.Cog):
    def __init__(self, bot):
        self.bot, self.s = bot, bot.store
        self.hue = 0.0
        self.recent = {}
        self.sil = set()  # (guild_id, god_id) with Silence on

    async def cog_load(self):
        self.rainbow.start()

    async def cog_unload(self):
        self.rainbow.cancel()

    # ---------- tiers ----------
    def tiers(self, m):
        ids = self.s.get(m.guild.id, "vcroles", {})
        have = {t for t, r in ids.items() if any(x.id == r for x in m.roles)}
        if "god" in have:
            have |= {"boss", "premium", "shield"}
        if "boss" in have:
            have |= {"premium", "shield"}
        return have

    def can(self, ctx, tier):
        return tier in self.tiers(ctx.author) or is_staff(self.bot, ctx.author)

    def immune(self, actor, target):
        if actor.id in (target.guild.owner_id, *self.bot.owner_ids):
            return False
        if "god" in self.tiers(target) and self.gm(target.guild.id, target.id):  # God mode: untouchable
            return True
        return "premium" in self.tiers(target) and "god" not in self.tiers(actor) and not is_staff(self.bot, actor)

    async def mine(self, ctx, allow=()):
        v = ctx.author.voice
        if not v or not v.channel:
            await ctx.send(embed=embed("Join a voice channel first."))
            return None, None
        ch, d = v.channel, self.s.get(ctx.guild.id, f"vc:{v.channel.id}")
        t = self.tiers(ctx.author)
        if not d:
            if any(a in t for a in allow):  # Boss/God can act in ANY call
                d = {"owner": 0, "co": []}
            else:
                await ctx.send(embed=embed("That isn't a temporary VC."))
                return None, None
        if not (ctx.author.id == d["owner"] or ctx.author.id in d["co"] or any(a in t for a in allow) or is_staff(self.bot, ctx.author)):
            await ctx.send(embed=embed("You don't own this VC."))
            return None, None
        return ch, d

    # ---------- setup ----------
    @commands.command()
    @perm("manage_channels")
    async def startup(self, ctx):
        cat = await ctx.guild.create_category("Join to Create")
        ch = await ctx.guild.create_voice_channel("➕ Join to Create", category=cat)
        self.s.set(ctx.guild.id, "j2c", ch.id)
        await ctx.send(embed=embed(f"Created {ch.mention}. Joining it spins up a private VC."))

    @commands.command()
    @perm("manage_channels")
    async def setupunmute(self, ctx):
        ch = await ctx.guild.create_voice_channel("🔊 Unmute Me")
        self.s.set(ctx.guild.id, "unmute_vc", ch.id)
        await ctx.send(embed=embed(f"Created {ch.mention}. Server-muted members who join get unmuted and sent back."))

    # ---------- paid roles ----------
    @commands.group(invoke_without_command=True)
    @perm("manage_roles")
    async def vcroles(self, ctx):
        await self.list_(ctx)

    @vcroles.command()
    async def setup(self, ctx):
        ids = self.s.get(ctx.guild.id, "vcroles", {})
        for k, (name, col) in TIERS.items():
            if not ctx.guild.get_role(ids.get(k, 0)):
                ids[k] = (await ctx.guild.create_role(name=name, colour=discord.Colour(col))).id
        self.s.set(ctx.guild.id, "vcroles", ids)
        await ctx.send(embed=embed("Tier roles ready: " + " ".join(f"<@&{i}>" for i in ids.values())))

    @vcroles.command(name="list")
    async def list_(self, ctx):
        ids = self.s.get(ctx.guild.id, "vcroles", {})
        await ctx.send(embed=embed(PRICES + "\n\n**Roles:** " + (" ".join(f"{k}=<@&{v}>" for k, v in ids.items()) or "not set up"),
                                   title="💎 VC Roles"))

    @vcroles.command()
    async def give(self, ctx, member: discord.Member, tier: str):
        await self.tier_change(ctx, member, tier, True)

    @vcroles.command()
    async def remove(self, ctx, member: discord.Member, tier: str):
        await self.tier_change(ctx, member, tier, False)

    async def tier_change(self, ctx, member, tier, add):
        rid = self.s.get(ctx.guild.id, "vcroles", {}).get(tier.lower())
        role = ctx.guild.get_role(rid) if rid else None
        if not role:
            return await ctx.send(embed=embed(f"Unknown tier. Options: {', '.join(TIERS)}"))
        await (member.add_roles(role) if add else member.remove_roles(role))
        await ctx.send(embed=embed(f"{'Gave' if add else 'Removed'} {role.mention} {'to' if add else 'from'} {member.mention}."))

    @vcroles.command(name="set")
    async def set_(self, ctx, tier: str, role: discord.Role):
        if tier.lower() not in TIERS:
            return await ctx.send(embed=embed(f"Options: {', '.join(TIERS)}"))
        ids = self.s.get(ctx.guild.id, "vcroles", {})
        ids[tier.lower()] = role.id
        self.s.set(ctx.guild.id, "vcroles", ids)
        await ctx.send(embed=embed(f"`{tier}` → {role.mention}"))

    # ---------- boss visuals ----------
    @tasks.loop(seconds=60)
    async def rainbow(self):
        self.hue = (self.hue + 0.08) % 1
        r, g, b = colorsys.hsv_to_rgb(self.hue, 0.9, 1)
        for guild in self.bot.guilds:
            if not self.s.get(guild.id, "boss_vis", False):
                continue
            rid = self.s.get(guild.id, "vcroles", {}).get("boss")
            role = guild.get_role(rid) if rid else None
            if role:
                try:
                    await role.edit(colour=discord.Colour.from_rgb(int(r * 255), int(g * 255), int(b * 255)))
                except discord.HTTPException:
                    pass

    @rainbow.before_loop
    async def _w(self):
        await self.bot.wait_until_ready()

    async def boss_vis(self, ctx, on):
        if not self.can(ctx, "boss"):
            return await ctx.send(embed=embed("VC Boss only."))
        self.s.set(ctx.guild.id, "boss_vis", on)
        rid = self.s.get(ctx.guild.id, "vcroles", {}).get("boss")
        role = ctx.guild.get_role(rid) if rid else None
        if role:
            await role.edit(colour=discord.Colour(BOSS_RED if on else 0))
        await ctx.send(embed=embed("Boss red + rainbow " + ("shown." if on else "hidden.")))

    @commands.command()
    async def bossoff(self, ctx):
        await self.boss_vis(ctx, False)

    @commands.command()
    async def bosson(self, ctx):
        await self.boss_vis(ctx, True)

    # ---------- temp VC lifecycle ----------
    @commands.Cog.listener()
    async def on_ready(self):
        for g in self.bot.guilds:
            for k, v in self.s.items(g.id, "vcg:"):
                if v.get("silence"):
                    self.sil.add((g.id, int(k.split(":")[1])))

    @commands.Cog.listener()
    async def on_voice_state_update(self, m, b, a):
        g = m.guild
        try:
            t = self.tiers(m)
            if ("shield" in t or ("god" in t and self.gm(g.id, m.id))) and ((a.mute and not b.mute) or (a.deaf and not b.deaf)):
                await m.edit(mute=False, deafen=False)
            if a.channel and a.channel != b.channel:
                if a.channel.id == self.s.get(g.id, "j2c"):
                    await self.make_vc(m, a.channel)
                elif a.channel.id == self.s.get(g.id, "unmute_vc"):
                    await m.edit(mute=False, deafen=False)
                    await m.move_to(b.channel)
            if b.channel and b.channel != a.channel:
                d = self.s.get(g.id, f"vc:{b.channel.id}")
                if d and not b.channel.members:
                    self.s.delete(g.id, f"vc:{b.channel.id}")
                    await b.channel.delete(reason="temp VC empty")
                if (g.id, m.id) in self.sil:  # a God leaving their call releases their silence
                    await self.toggle_silence(m, force=False)
                for gid, uid in list(self.sil):  # a silenced person leaving the call is released
                    if gid == g.id and uid != m.id:
                        st = self.gst(gid, uid)
                        if m.id in st["silenced"]:
                            st["silenced"].remove(m.id)
                            self.gsave(gid, uid, st)
                            if a.channel and a.mute:
                                await m.edit(mute=False)
                if "premium" in t or self.gst(g.id, m.id)["anti"]:
                    self.recent[(g.id, m.id)] = (b.channel.id, a.channel.id if a.channel else None, time.time())
            await self.follow_logic(m, a)
            if a.channel:
                await self.enforce(a.channel)
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry):
        """Premium+ (or ,antidrag on): if someone moves them out of a call, put them back.
        Discord can't reconnect a user who was disconnected, only moved."""
        if entry.action != discord.AuditLogAction.member_move:
            return
        g, actor = entry.guild, entry.user
        if not actor or actor.id == self.bot.user.id:
            return
        am = g.get_member(actor.id)
        exempt = bool(am and ("god" in self.tiers(am) or is_staff(self.bot, am)))
        dest = getattr(getattr(entry, "extra", None), "channel", None)
        for (gid, uid), (frm, to, ts) in list(self.recent.items()):
            if gid != g.id or uid == actor.id or time.time() - ts >= 6 or not (to and dest and to == dest.id):
                continue
            if exempt and not self.gst(g.id, uid)["anti"]:
                continue
            m, back = g.get_member(uid), g.get_channel(frm)
            if m and back and m.voice:
                try:
                    await m.move_to(back)
                except discord.HTTPException:
                    pass
            self.recent.pop((gid, uid), None)

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        """VC Boss+: timeouts get undone. Also keeps ,vc strip'd people stripped."""
        if after.timed_out_until and after.timed_out_until != before.timed_out_until and "boss" in self.tiers(after):
            try:
                await after.timeout(None, reason="VC Boss protection")
            except discord.HTTPException:
                pass
        if after.id in self.s.get(after.guild.id, "godstrip", []) and len(after.roles) > len(before.roles) and dangerous_roles(after):
            try:
                await self.bot.get_cog("Moderation").do_strip(after)
            except discord.HTTPException:
                pass

    async def make_vc(self, m, j2c):
        g = m.guild
        ids = self.s.get(g.id, "vcroles", {})
        ow = {m: PO(connect=True, view_channel=True)}
        for t in ("premium", "boss", "god"):
            r = g.get_role(ids.get(t, 0))
            if r:
                ow[r] = PO(connect=True, view_channel=True)
        ch = await g.create_voice_channel(f"{m.display_name}'s VC", category=j2c.category, overwrites=ow)
        self.s.set(g.id, f"vc:{ch.id}", {"owner": m.id, "co": []})
        await m.move_to(ch)

    async def follow_logic(self, m, a):
        g = m.guild
        vcf = self.s.get(g.id, "vcf", {"follow": {}, "stuck": {}})
        if a.channel:
            for kind in ("follow", "stuck"):
                for tid in vcf[kind].get(str(m.id), []):
                    t = g.get_member(tid)
                    if t and t.voice and t.voice.channel and t.voice.channel != a.channel:
                        await t.move_to(a.channel)
        for bid, ids in vcf["stuck"].items():
            if m.id in ids and a.channel:
                boss = g.get_member(int(bid))
                if boss and boss.voice and boss.voice.channel and boss.voice.channel != a.channel:
                    await m.move_to(boss.voice.channel)

    # ---------- God panel state ----------
    def gst(self, gid, uid):
        d = {**DEFAULT_G, "marked": [], "silenced": []}
        d.update(self.s.get(gid, f"vcg:{uid}", {}))
        return d

    def gsave(self, gid, uid, d):
        self.s.set(gid, f"vcg:{uid}", d)

    def gm(self, gid, uid):
        return self.gst(gid, uid)["god"]

    def panel_embed(self, member):
        st = self.gst(member.guild.id, member.id)
        ch = member.voice.channel if member.voice and member.voice.channel else None
        onoff = lambda b: "**On**" if b else "**Off**"
        marked = "Everyone in this call" if st["all"] else (" ".join(f"<@{i}>" for i in st["marked"]) or "Nobody")
        L = [f"➤ **{ch.name if ch else 'Not in a call'}**", f"`{len(ch.members) if ch else 0}` in call", "",
             "**Silence**", f"— {onoff(st['silence'])}", "**God mode**", f"— {onoff(st['god'])}",
             "**Stuck**", f"— {onoff(st['stuck'])}", "**Marked**", f"📞 {marked}", "**More**"]
        L += [f"`{PREFIX}{c}` — {d}" for c, d in PANEL_MORE]
        L += ["**Stuck Control** — Locked", "**God Ban Control** — Locked", "**Timeout Control** — Locked"]
        e = embed("\n".join(L), color=GREY)
        e.set_author(name="VC God", icon_url=member.display_avatar.url)
        e.set_image(url="attachment://god_banner.gif")
        e.remove_footer()
        return e

    def silence_targets(self, ch, god, st):
        out = []
        for m in ch.members:
            if m.id == god.id or m.bot:
                continue
            if st["marked"] and not st["all"] and m.id not in st["marked"]:
                continue
            if "shield" in self.tiers(m) or ("god" in self.tiers(m) and self.gm(ch.guild.id, m.id)):
                continue
            out.append(m)
        return out

    async def enforce(self, ch):
        """Keep silenced people server-muted. Even if they unmute themselves (or the Unmute Me VC does), it's put back."""
        g = ch.guild
        for god in list(ch.members):
            if (g.id, god.id) not in self.sil:
                continue
            st = self.gst(g.id, god.id)
            if not st["silence"]:
                continue
            for m in self.silence_targets(ch, god, st):
                if not m.voice.mute:
                    try:
                        await m.edit(mute=True, reason=f"silenced by {god}")
                    except discord.HTTPException:
                        continue
                if m.id not in st["silenced"]:
                    st["silenced"].append(m.id)
            self.gsave(g.id, god.id, st)

    async def release_silence(self, g, uid):
        st = self.gst(g.id, uid)
        for i in st["silenced"]:
            t = g.get_member(i)
            if t and t.voice and t.voice.mute:
                try:
                    await t.edit(mute=False)
                except discord.HTTPException:
                    pass
        st["silenced"] = []
        self.gsave(g.id, uid, st)

    async def toggle_silence(self, m, force=None):
        g = m.guild
        st = self.gst(g.id, m.id)
        st["silence"] = (not st["silence"]) if force is None else force
        self.gsave(g.id, m.id, st)
        if st["silence"]:
            self.sil.add((g.id, m.id))
            if m.voice and m.voice.channel:
                await self.enforce(m.voice.channel)
        else:
            self.sil.discard((g.id, m.id))
            await self.release_silence(g, m.id)
        return st["silence"]

    async def after_mark(self, m):
        st = self.gst(m.guild.id, m.id)
        if st["stuck"]:
            await self.sync_stuck(m)
        if st["silence"]:
            await self.release_silence(m.guild, m.id)
            if m.voice and m.voice.channel:
                await self.enforce(m.voice.channel)

    def stuck_pool(self, m, st):
        if st["all"]:
            ch = m.voice.channel if m.voice else None
            pool = [x for x in ch.members if x.id != m.id and not x.bot] if ch else []
        else:
            pool = [x for x in (m.guild.get_member(i) for i in st["marked"]) if x]
        return [x for x in pool if not self.immune(m, x)]

    async def sync_stuck(self, m):
        g = m.guild
        st = self.gst(g.id, m.id)
        vcf = self.s.get(g.id, "vcf", {"follow": {}, "stuck": {}})
        ch = m.voice.channel if m.voice else None
        if st["stuck"]:
            users = self.stuck_pool(m, st)
            vcf["stuck"][str(m.id)] = [x.id for x in users]
            self.s.set(g.id, "vcf", vcf)
            for x in users:
                if ch and x.voice and x.voice.channel != ch:
                    try:
                        await x.move_to(ch)
                    except discord.HTTPException:
                        pass
        else:
            vcf["stuck"].pop(str(m.id), None)
            self.s.set(g.id, "vcf", vcf)

    async def do_nuke(self, member):
        v = member.voice
        if not v or not v.channel:
            return "Join the call you want to nuke."
        old, g = v.channel, member.guild
        new = await old.clone(reason=f"vc nuke by {member}")  # clone keeps name, overwrites (perms), limit, bitrate
        await new.edit(position=old.position)
        d = self.s.get(g.id, f"vc:{old.id}")
        if d:
            self.s.set(g.id, f"vc:{new.id}", d)
            self.s.delete(g.id, f"vc:{old.id}")
        members = list(old.members)
        await member.move_to(new)
        for m in members:
            if m.id != member.id:
                try:
                    await m.move_to(new)
                except discord.HTTPException:
                    pass
        await old.delete(reason="vc nuke")
        return f"💥 Call nuked and rebuilt with the same name, perms and settings. Moved {len(members)} member(s) back in."

    # ---------- tier help ----------
    def help_embed(self, member, tier):
        h = HELP[tier]
        unlocked = tier in self.tiers(member)
        L = ["**Status**", f"— **{'Unlocked' if unlocked else 'Locked'}**", "**Perks**"]
        L += [f"• {p}" for p in h["perks"]]
        L += ["**Commands**"] + [f"`{PREFIX}{c}` — {d}" for c, d in h["cmds"]]
        e = embed("\n".join(L), color=GREY)
        e.set_author(name=h["name"], icon_url=member.display_avatar.url)
        e.set_image(url="attachment://god_banner.gif")
        e.remove_footer()
        return e

    async def send_help(self, ctx, tier):
        kw = {"file": discord.File(BANNER, filename="god_banner.gif")} if os.path.exists(BANNER) else {}
        await ctx.send(embed=self.help_embed(ctx.author, tier), **kw)

    async def send_panel(self, ctx):
        kw = {"file": discord.File(BANNER, filename="god_banner.gif")} if os.path.exists(BANNER) else {}
        await ctx.send(embed=self.panel_embed(ctx.author), view=GodPanel(self, ctx.author), **kw)

    @commands.command(aliases=["vcpremium"])
    async def premium(self, ctx):
        await self.send_help(ctx, "premium")

    @commands.command(aliases=["vcboss"])
    async def boss(self, ctx):
        await self.send_help(ctx, "boss")

    @commands.command(aliases=["vcgod"])
    async def god(self, ctx):
        """VC God control panel (read-only help if you don't have VC God)."""
        if self.can(ctx, "god"):
            return await self.send_panel(ctx)
        await self.send_help(ctx, "god")

    # ---------- ,vc ----------
    @commands.group(invoke_without_command=True)
    @commands.check(vc_not_blocked)
    async def vc(self, ctx):
        if self.can(ctx, "god"):
            return await self.send_panel(ctx)
        await ctx.send(embed=embed("\n".join(f"`{PREFIX}vc {c}`" for c in
                                             ["claim", "steal", "follow @u", "stuck @u", "kick @u", "ban @u", "unban @u", "permit @u",
                                              "drag @u", "transfer @u", "share @u", "mute @u|all", "unmute @u|all", "lock", "unlock",
                                              "limit N", "rename name", "unfollow @u", "unstuck @u"]),
                                   title="🔊 Voice tools"))

    @vc.command()
    async def claim(self, ctx):
        ch, d = None, None
        v = ctx.author.voice
        if not v or not v.channel:
            return await ctx.send(embed=embed("Join the VC you want to claim."))
        ch, d = v.channel, self.s.get(ctx.guild.id, f"vc:{v.channel.id}")
        if not d:
            return await ctx.send(embed=embed("That isn't a temporary VC."))
        if d["owner"] in [x.id for x in ch.members]:
            return await ctx.send(embed=embed("The owner is still in the call."))
        d["owner"] = ctx.author.id
        self.s.set(ctx.guild.id, f"vc:{ch.id}", d)
        await ctx.send(embed=embed(f"{ctx.author.mention} now owns {ch.mention}."))

    @vc.command()
    async def steal(self, ctx, member: discord.Member = None):
        if not self.can(ctx, "boss"):
            return await ctx.send(embed=embed("VC Boss only."))
        if member:
            if not (ctx.author.voice and ctx.author.voice.channel and member.voice):
                return await ctx.send(embed=embed("You and the target both need to be in voice."))
            if self.immune(ctx.author, member):
                return await ctx.send(embed=embed("They're protected."))
            await member.move_to(ctx.author.voice.channel)
            return await ctx.send(embed=embed(f"Pulled {member.mention} into your call."))
        v = ctx.author.voice
        d = v and v.channel and self.s.get(ctx.guild.id, f"vc:{v.channel.id}")
        if not d:
            return await ctx.send(embed=embed("Join a temporary VC to take it."))
        d["owner"] = ctx.author.id
        self.s.set(ctx.guild.id, f"vc:{v.channel.id}", d)
        await ctx.send(embed=embed(f"You took over {v.channel.mention}."))

    async def link(self, ctx, member, kind, limit_boss):
        if not self.can(ctx, "boss"):
            return await ctx.send(embed=embed("VC Boss only."))
        vcf = self.s.get(ctx.guild.id, "vcf", {"follow": {}, "stuck": {}})
        lst = vcf[kind].setdefault(str(ctx.author.id), [])
        unlimited = "god" in self.tiers(ctx.author) or is_staff(self.bot, ctx.author)
        if member.id not in lst:
            if not unlimited and len(lst) >= limit_boss:
                return await ctx.send(embed=embed(f"Boss limit is {limit_boss}. VC God is unlimited."))
            if self.immune(ctx.author, member):
                return await ctx.send(embed=embed("They're protected."))
            lst.append(member.id)
        self.s.set(ctx.guild.id, "vcf", vcf)
        if ctx.author.voice and ctx.author.voice.channel and member.voice and member.voice.channel:
            await member.move_to(ctx.author.voice.channel)
        await ctx.send(embed=embed(f"{member.mention} will {'follow you' if kind == 'follow' else 'be stuck to your call'}."))

    async def unlink(self, ctx, member, kind):
        vcf = self.s.get(ctx.guild.id, "vcf", {"follow": {}, "stuck": {}})
        lst = vcf[kind].get(str(ctx.author.id), [])
        if member.id in lst:
            lst.remove(member.id)
        self.s.set(ctx.guild.id, "vcf", vcf)
        await ctx.send(embed=embed(f"Released {member.mention}."))

    @vc.command()
    async def follow(self, ctx, member: discord.Member):
        await self.link(ctx, member, "follow", 1)

    @vc.command()
    async def stuck(self, ctx, member: discord.Member):
        await self.link(ctx, member, "stuck", 2)

    @vc.command()
    async def unfollow(self, ctx, member: discord.Member):
        await self.unlink(ctx, member, "follow")

    @vc.command()
    async def unstuck(self, ctx, member: discord.Member):
        await self.unlink(ctx, member, "stuck")

    @vc.command()
    async def kick(self, ctx, member: discord.Member):
        ch, d = await self.mine(ctx, ("boss",))
        if not ch:
            return
        if self.immune(ctx.author, member):
            return await ctx.send(embed=embed("They're protected (VC Premium)."))
        if member.voice and member.voice.channel == ch:
            await member.move_to(None)
        await ctx.send(embed=embed(f"Kicked {member.mention} from the call."))

    @vc.command()
    async def ban(self, ctx, member: discord.Member):
        ch, d = await self.mine(ctx, ("boss",))
        if not ch:
            return
        if self.immune(ctx.author, member):
            return await ctx.send(embed=embed("They're protected (VC Premium)."))
        await ch.set_permissions(member, connect=False)
        if member.voice and member.voice.channel == ch:
            await member.move_to(None)
        await ctx.send(embed=embed(f"Banned {member.mention} from {ch.mention}."))

    @vc.command()
    async def unban(self, ctx, member: discord.Member):
        ch, d = await self.mine(ctx, ("boss",))
        if ch:
            await ch.set_permissions(member, connect=None)
            await ctx.send(embed=embed(f"Unbanned {member.mention}."))

    @vc.command()
    async def permit(self, ctx, member: discord.Member):
        ch, d = await self.mine(ctx)
        if ch:
            await ch.set_permissions(member, connect=True, view_channel=True)
            await ctx.send(embed=embed(f"{member.mention} can join {ch.mention}."))

    @vc.command()
    async def drag(self, ctx, member: discord.Member):
        if not (has_perm(self.bot, ctx.author, "move_members") or self.can(ctx, "boss")):
            return await ctx.send(embed=embed("VC Boss and up only."))
        if not (ctx.author.voice and ctx.author.voice.channel and member.voice):
            return await ctx.send(embed=embed("You and the target both need to be in voice."))
        await member.move_to(ctx.author.voice.channel)
        await ctx.send(embed=embed(f"Moved {member.mention}."))

    @vc.command()
    async def transfer(self, ctx, member: discord.Member):
        ch, d = await self.mine(ctx)
        if ch:
            d["owner"] = member.id
            self.s.set(ctx.guild.id, f"vc:{ch.id}", d)
            await ctx.send(embed=embed(f"{member.mention} now owns {ch.mention}."))

    @vc.command()
    async def share(self, ctx, member: discord.Member):
        ch, d = await self.mine(ctx)
        if ch:
            if member.id not in d["co"]:
                d["co"].append(member.id)
            self.s.set(ctx.guild.id, f"vc:{ch.id}", d)
            await ctx.send(embed=embed(f"{member.mention} is now a co-owner."))

    async def vmute(self, ctx, target, state):
        if not self.can(ctx, "boss"):
            return await ctx.send(embed=embed("VC Boss and up only."))
        ch, d = await self.mine(ctx)
        if not ch:
            return
        if target.lower() == "all":
            if not self.can(ctx, "god"):
                return await ctx.send(embed=embed("Muting the whole call is VC God only."))
            for x in ch.members:
                if x != ctx.author and (not state or "shield" not in self.tiers(x)):
                    try:
                        await x.edit(mute=state)
                    except discord.HTTPException:
                        pass
            return await ctx.send(embed=embed(("Muted" if state else "Unmuted") + " everyone else."))
        m = await commands.MemberConverter().convert(ctx, target)
        if state and "shield" in self.tiers(m):
            return await ctx.send(embed=embed("They can't be muted (VC Boss)."))
        await m.edit(mute=state)
        await ctx.send(embed=embed(f"{'Muted' if state else 'Unmuted'} {m.mention}."))

    @vc.command(name="mute")
    async def vc_mute(self, ctx, target: str):
        await self.vmute(ctx, target, True)

    @vc.command(name="unmute")
    async def vc_unmute(self, ctx, target: str):
        await self.vmute(ctx, target, False)

    @vc.command()
    async def lock(self, ctx):
        ch, d = await self.mine(ctx)
        if ch:
            await ch.set_permissions(ctx.guild.default_role, connect=False)
            await ctx.send(embed=embed(f"🔒 Locked {ch.mention}."))

    @vc.command()
    async def unlock(self, ctx):
        ch, d = await self.mine(ctx)
        if ch:
            await ch.set_permissions(ctx.guild.default_role, connect=None)
            await ctx.send(embed=embed(f"🔓 Unlocked {ch.mention}."))

    @vc.command()
    async def limit(self, ctx, n: int):
        ch, d = await self.mine(ctx)
        if ch:
            await ch.edit(user_limit=max(0, min(n, 99)))
            await ctx.send(embed=embed(f"User limit set to {n or 'unlimited'}."))

    @vc.command()
    async def rename(self, ctx, *, name: str):
        ch, d = await self.mine(ctx)
        if ch:
            await ch.edit(name=name[:100])
            await ctx.send(embed=embed(f"Renamed to **{name[:100]}**."))

    @vc.command()
    async def strip(self, ctx, member: discord.Member):
        if not self.can(ctx, "god"):
            return await ctx.send(embed=embed("VC God only."))
        if member.id == ctx.guild.owner_id:
            return await ctx.send(embed=embed("Can't strip the server owner."))
        if self.immune(ctx.author, member):
            return await ctx.send(embed=embed("They're in God mode."))
        lst = self.s.get(ctx.guild.id, "godstrip", [])
        if member.id not in lst:
            lst.append(member.id)
            self.s.set(ctx.guild.id, "godstrip", lst)
        rs = await self.bot.get_cog("Moderation").do_strip(member)
        await ctx.send(embed=embed(f"Stripped {len(rs)} role(s) from {member.mention} and they stay stripped. "
                                   f"`{PREFIX}vc unstrike @user` ends it."))

    @vc.command()
    async def unstrike(self, ctx, member: discord.Member):
        if not self.can(ctx, "god"):
            return await ctx.send(embed=embed("VC God only."))
        self.s.set(ctx.guild.id, "godstrip", [i for i in self.s.get(ctx.guild.id, "godstrip", []) if i != member.id])
        k = f"stripped:{member.id}"
        roles = [r for r in (ctx.guild.get_role(i) for i in self.s.get(ctx.guild.id, k, [])) if r and r < ctx.guild.me.top_role]
        if roles:
            await member.add_roles(*roles, reason=f"unstrike by {ctx.author}")
        self.s.delete(ctx.guild.id, k)
        await ctx.send(embed=embed(f"Strip ended for {member.mention}." + (f" Gave back {len(roles)} role(s)." if roles else "")))

    @vc.command()
    async def nuke(self, ctx):
        if not self.can(ctx, "god"):
            return await ctx.send(embed=embed("VC God only."))
        await ctx.send(embed=embed(await self.do_nuke(ctx.author)))

    @vc.command()
    async def silence(self, ctx):
        if not self.can(ctx, "god"):
            return await ctx.send(embed=embed("VC God only."))
        if not (ctx.author.voice and ctx.author.voice.channel):
            return await ctx.send(embed=embed("Join a call first."))
        on = await self.toggle_silence(ctx.author)
        await ctx.send(embed=embed("🔇 Silence on. Marked people (or everyone else if nobody is marked) stay muted, even if they "
                                   "unmute themselves, until you run this again." if on else "🔊 Silence off. Everyone is released."))

    @vc.command()
    async def block(self, ctx):
        if not self.can(ctx, "god"):
            return await ctx.send(embed=embed("VC God only."))
        st = self.gst(ctx.guild.id, ctx.author.id)
        st["block"] = not st["block"]
        self.gsave(ctx.guild.id, ctx.author.id, st)
        await ctx.send(embed=embed("⛔ VC commands are blocked for everyone in your call." if st["block"] else "VC commands unblocked."))

    @vc.command()
    async def raid(self, ctx, target: Union[discord.VoiceChannel, discord.Member]):
        if not self.can(ctx, "god"):
            return await ctx.send(embed=embed("VC God only."))
        v = ctx.author.voice
        if not (v and v.channel):
            return await ctx.send(embed=embed("Join a call first."))
        dest = target if isinstance(target, discord.VoiceChannel) else (target.voice.channel if target.voice else None)
        if not dest or dest == v.channel:
            return await ctx.send(embed=embed("Pick a different voice channel, or someone who's in a call."))
        n = 0
        for m in list(v.channel.members):
            try:
                await m.move_to(dest)
                n += 1
            except discord.HTTPException:
                pass
        await ctx.send(embed=embed(f"🚀 Dumped {n} people into {dest.mention}."))

    @vc.command()
    async def summon(self, ctx, count: int = 1):
        if not self.can(ctx, "god"):
            return await ctx.send(embed=embed("VC God only."))
        v = ctx.author.voice
        if not (v and v.channel):
            return await ctx.send(embed=embed("Join a call first."))
        pool = [m for ch in ctx.guild.voice_channels if ch not in (v.channel, ctx.guild.afk_channel) for m in ch.members
                if not m.bot and not self.immune(ctx.author, m)]
        picks = random.sample(pool, min(max(1, min(count, 5)), len(pool)))
        for m in picks:
            try:
                await m.move_to(v.channel)
            except discord.HTTPException:
                pass
        await ctx.send(embed=embed(("Pulled in " + " ".join(m.mention for m in picks)) if picks else "Nobody to pull in right now."))

    @commands.command()
    async def antidrag(self, ctx, state: str = None):
        if not self.can(ctx, "premium"):
            return await ctx.send(embed=embed("VC Premium and up only."))
        st = self.gst(ctx.guild.id, ctx.author.id)
        st["anti"] = (state.lower() == "on") if state and state.lower() in ("on", "off") else not st["anti"]
        self.gsave(ctx.guild.id, ctx.author.id, st)
        await ctx.send(embed=embed("🛡️ Anti-drag on: if anyone (even staff) drags you out of a call, I'll put you back." if st["anti"]
                                   else "Anti-drag off."))


async def setup(bot):
    await bot.add_cog(Voice(bot))

import time
import discord
from discord.ext import commands, tasks
from utils import *


class Channels(commands.Cog):
    def __init__(self, bot):
        self.bot, self.s = bot, bot.store

    async def cog_load(self):
        self.autonuker.start()

    async def cog_unload(self):
        self.autonuker.cancel()

    @commands.command()
    @perm("manage_channels")
    async def lock(self, ctx, channel: discord.TextChannel = None):
        ch = channel or ctx.channel
        await ch.set_permissions(ctx.guild.default_role, send_messages=False)
        await ctx.send(embed=embed(f"🔒 Locked {ch.mention}."))

    @commands.command()
    @perm("manage_channels")
    async def unlock(self, ctx, channel: discord.TextChannel = None):
        ch = channel or ctx.channel
        await ch.set_permissions(ctx.guild.default_role, send_messages=None)
        await ctx.send(embed=embed(f"🔓 Unlocked {ch.mention}."))

    @commands.command()
    @perm("manage_channels")
    async def hide(self, ctx, channel: discord.TextChannel = None):
        ch = channel or ctx.channel
        await ch.set_permissions(ctx.guild.default_role, view_channel=False)
        await ctx.send(embed=embed(f"Hid {ch.mention}."))

    @commands.command()
    @perm("manage_channels")
    async def unhide(self, ctx, channel: discord.TextChannel = None):
        ch = channel or ctx.channel
        await ch.set_permissions(ctx.guild.default_role, view_channel=None)
        await ctx.send(embed=embed(f"Unhid {ch.mention}."))

    @commands.command()
    @perm("manage_channels")
    async def slowmode(self, ctx, seconds: int = 0):
        await ctx.channel.edit(slowmode_delay=max(0, min(seconds, 21600)))
        await ctx.send(embed=embed(f"Slowmode set to {seconds}s."))

    async def do_nuke(self, ch):
        new = await ch.clone(reason="nuke")
        await new.edit(position=ch.position)
        an = self.s.get(ch.guild.id, "autonuke", {})
        if str(ch.id) in an:
            an[str(new.id)] = an.pop(str(ch.id))
            self.s.set(ch.guild.id, "autonuke", an)
        await ch.delete(reason="nuke")
        await new.send(embed=embed("💥 Channel nuked."))
        return new

    @commands.command()
    @perm("manage_channels")
    async def nuke(self, ctx):
        await self.do_nuke(ctx.channel)

    @commands.command()
    @perm("manage_channels")
    async def autonuke(self, ctx, interval: str, channel: discord.TextChannel = None):
        ch = channel or ctx.channel
        an = self.s.get(ctx.guild.id, "autonuke", {})
        if interval.lower() == "off":
            an.pop(str(ch.id), None)
            txt = f"Autonuke off for {ch.mention}."
        else:
            secs = parse_duration(interval)
            if not secs or secs < 600:
                return await ctx.send(embed=embed("Interval like `12h` or `1d` (minimum 10m), or `off`."))
            an[str(ch.id)] = {"every": secs, "last": time.time()}
            txt = f"{ch.mention} will be nuked every {interval}."
        self.s.set(ctx.guild.id, "autonuke", an)
        await ctx.send(embed=embed(txt))

    @tasks.loop(minutes=1)
    async def autonuker(self):
        for g in self.bot.guilds:
            an = self.s.get(g.id, "autonuke", {})
            for cid, d in list(an.items()):
                ch = g.get_channel(int(cid))
                if not ch:
                    an.pop(cid)
                    self.s.set(g.id, "autonuke", an)
                elif time.time() - d["last"] >= d["every"]:
                    d["last"] = time.time()
                    self.s.set(g.id, "autonuke", an)
                    try:
                        await self.do_nuke(ch)
                    except discord.HTTPException:
                        pass

    @autonuker.before_loop
    async def _w(self):
        await self.bot.wait_until_ready()

    # ---------- nicknames ----------
    @commands.command()
    @perm("manage_nicknames")
    async def nick(self, ctx, member: discord.Member, *, nickname: str = None):
        if not outranks(ctx, member):
            return await ctx.send(embed=embed("You can't change that member's nickname."))
        await member.edit(nick=nickname)
        await ctx.send(embed=embed(f"Nickname for {member.mention} {'set' if nickname else 'reset'}."))

    @commands.command()
    @perm("manage_nicknames")
    async def forcenickname(self, ctx, member: discord.Member, *, nickname: str):
        fn = self.s.get(ctx.guild.id, "forcenick", {})
        if nickname.lower() == "off":
            fn.pop(str(member.id), None)
            txt = f"Released nickname for {member.mention}."
        else:
            fn[str(member.id)] = nickname
            await member.edit(nick=nickname)
            txt = f"{member.mention} is locked to **{nickname}**."
        self.s.set(ctx.guild.id, "forcenick", fn)
        await ctx.send(embed=embed(txt))

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        want = self.s.get(after.guild.id, "forcenick", {}).get(str(after.id))
        if want and after.nick != want:
            try:
                await after.edit(nick=want, reason="forcenickname")
            except discord.HTTPException:
                pass

    # ---------- channel modes ----------
    async def flag(self, ctx, key, label):
        lst = self.s.get(ctx.guild.id, key, [])
        if ctx.channel.id in lst:
            lst.remove(ctx.channel.id)
            txt = f"{label} off."
        else:
            lst.append(ctx.channel.id)
            txt = f"{label} on."
        self.s.set(ctx.guild.id, key, lst)
        await ctx.send(embed=embed(txt))

    @commands.command()
    @perm("manage_channels")
    async def imgonly(self, ctx):
        await self.flag(ctx, "imgonly", "Images-only mode")

    @commands.command()
    @perm("manage_channels")
    async def cmdonly(self, ctx):
        await self.flag(ctx, "cmdonly", "Commands-only mode")

    @commands.command()
    @perm("manage_messages")
    async def stickymessage(self, ctx, *, text: str):
        st = self.s.get(ctx.guild.id, "sticky", {})
        if text.lower() == "off":
            st.pop(str(ctx.channel.id), None)
            txt = "Sticky message removed."
        else:
            st[str(ctx.channel.id)] = {"text": text, "last": 0}
            txt = "Sticky message set."
        self.s.set(ctx.guild.id, "sticky", st)
        await ctx.send(embed=embed(txt))

    @commands.Cog.listener()
    async def on_message(self, m):
        if not m.guild:
            return
        g, cid = m.guild.id, m.channel.id
        if m.author.bot:
            if m.author.id == self.bot.user.id:
                return
        elif not has_perm(self.bot, m.author, "manage_messages"):
            if cid in self.s.get(g, "imgonly", []) and not m.attachments and not any(e.type == "image" for e in m.embeds):
                return await m.delete()
            if cid in self.s.get(g, "cmdonly", []) and not m.content.startswith(PREFIX):
                return await m.delete()
        st = self.s.get(g, "sticky", {})
        s = st.get(str(cid))
        if s:
            try:
                if s["last"]:
                    await m.channel.get_partial_message(s["last"]).delete()
            except discord.HTTPException:
                pass
            new = await m.channel.send(s["text"])
            s["last"] = new.id
            self.s.set(g, "sticky", st)


async def setup(bot):
    await bot.add_cog(Channels(bot))

import discord
from discord.ext import commands
from utils import PREFIX, BRAND, embed

CATS = {
"Antinuke": ("🛡️", """antinuke|Overview
antinuke admin|Admins
antinuke whitelist|Exempt
anwl|Exempt (alias)
antinuke ban|Mass bans
antinuke kick|Mass kicks
antinuke role|Role edits
antinuke channel|Channels
antinuke emoji|Emojis
antinuke webhook|Webhooks
antinuke vanity|Vanity URL
antinuke botadd|New bots
antinuke permissions|Perms
antinuke config|Settings
antinuke list|Modules
antinuke admins|Admin list
bind staff|Staff role"""),
"Moderation": ("🔨", """ban|Ban a user
unban|Unban a user
unbanall|Unban everyone
hardban|Persistent ban
unhardban|Remove hardban
kick|Kick a member
accept|Accept a pending join
jail|Restrict a member
unjail|Release a member
timeout|Time out a member
untimeout|End a timeout
mute|Block chat
unmute|Allow chat
imagemute|Block media
imageunmute|Allow media
pic|Pictures in text
unpic|Remove pictures
picbl|Lock pictures
unpicbl|Unlock pictures
reactionmute|Block reacts
reactionunmute|Allow reacts
warn|Warn a member
warnings|List warnings
clearwarnings|Clear warnings
strip|Remove staff roles
autostrip|Strip admin/staff perms now and anyone who roles them
setupmute|Create mute roles
modstats|Moderator totals
modhistory|User moderation history
rolehistory|Who gave or removed roles
restoreroles|Give back stripped roles"""),
"Purge": ("🧹", """purge|Recent messages
purge bots|Bot messages
bc|Bot + , command messages only
purge humans|User messages
purge links|Links
purge images|Images
purge files|Attachments
purge embeds|Embeds
purge emoji|Emojis
purge stickers|Stickers
purge reactions|Reactions
purge mentions|Mentions
purge webhooks|Webhook posts
purge contains|By text
purge startswith|By prefix
purge endswith|By suffix
purge after|After an ID
purge before|Before an ID
purge between|Between IDs
purge upto|Up to an ID"""),
"Roles": ("🎭", """roles|Browse roles
role|Toggle roles
role add|Add roles
role remove|Remove roles
role create|Create a role
role delete|Delete a role
role rename|Rename a role
role color|Recolor a role
role hoist|Toggle hoisting
role icon|Set role icon
role all|Give everyone
role humans|Give humans
role bots|Give bots
role info|Role details
inrole|Members in role"""),
"Channels": ("📝", """lock|Lock a channel
unlock|Unlock a channel
hide|Hide a channel
unhide|Unhide a channel
slowmode|Set slowmode
nuke|Reset a channel
autonuke|Auto-nuke on a schedule
forcenickname|Lock nickname
nick|Change nickname
imgonly|Images only
cmdonly|Commands only
stickymessage|Pin to bottom"""),
"Configuration": ("⚙️", """filter|Blocked words
invoke|Custom responses
fakepermissions|Role access
alias|Create aliases
reactionrole|Reaction roles
autoreact|Auto reactions
autoresponder|Auto replies
welcome|Welcome messages
pingonjoin|Ping new members
ladder|Call-hour / message / rank reward roles
ladder preset|Create the reward roles (0 colour) + full ladder
disablecommand|Turn off
enablecommand|Turn on"""),
"Utility": ("✨", """ping|Bot latency
health|Gateway, REST, uptime
doctor|Config, connectivity, credentials
afk|Set AFK status
snipe|Deleted message
editsnipe|Edited message
reactionsnipe|Removed reaction
clearsnipe|Clear snipes
steal|Add an emoji
userinformation|Member information
stats|Call time, messages and reward progress
lb|Voice + message leaderboard
serverinfo|Server information
img|Image search"""),
"Socials": ("📱", """instagram|Instagram profile
roblox|Roblox profile
tiktok|TikTok profile
twitter|X / Twitter profile
youtube|YouTube channel
twitch|Twitch channel
snapchat|Snapchat profile
github|GitHub profile
soundcloud|SoundCloud profile
pinterest|Pinterest profile"""),
"Voice": ("🔊", """startup|Create J2C channels
setupunmute|Create the Unmute Me VC
vc|Voice channel tools
vc claim|Claim a VC
vc steal|Boss: take any call
vc follow|Boss: follow 1 user
vc stuck|Boss: keep 2 users
bossoff|Boss: hide red + rainbow
bosson|Boss: show red + rainbow
vc kick|Kick from your VC
vc ban|Ban from your VC
vc unban|Unban from your VC
vc permit|Allow into VC
vc drag|Admin: move a member
vc transfer|Transfer ownership
vc share|Add a co-owner
vc mute|Mute in your VC (VC Boss)
vc lock|Lock your VC
vc unlock|Unlock your VC
vc limit|Set a user limit
vc rename|Rename your VC
vc nuke|God: delete + rebuild the call, everyone moved back
vc unfollow|Release a followed user
vc unstuck|Release a stuck user
vc strip|God: strip roles (kept stripped)
vc unstrike|God: end a strip
vc silence|God: mute the call, they can't undo it
vc block|God: block vc cmds in your call
vc raid|God: dump your call into another
vc summon|God: pull 1-5 people in
antidrag|Drags put you back"""),
"VC Roles": ("💎", """premium|VC Premium help
boss|VC Boss help
god|VC God panel
vcroles setup|Create the 3 VC roles (premium, boss, god)
vcroles give|Give a tier to a member
vcroles remove|Take a tier away
vcroles set|Point a tier at an existing role
vcroles list|Tiers and prices"""),
"Shop": ("🛒", """shop|Price list
grant botadmin|Give bot admin (owner only)
grant customrole|Create + give a custom role
grant fulladmin|Give the Full Admin role
grant topdisplay|Top-hoisted display role + admin
grant topcustom|Custom top display + admin
revoke botadmin|Remove bot admin
revoke role|Remove any role from a member
promo post|Post a promo (everyone/here/none ping)
pingonjoin|Ping new members (optional duration)"""),
"Backup": ("💾", """backup|Backup commands
save|Save a backup
load|Prepare a restore
confirm|Confirm a restore
backups|List backups / server IDs
deletebackup|Delete a backup
autorole|Join roles + backup restore toggle"""),
}


def cat_embed(name):
    emoji, body = CATS[name]
    lines = []
    for l in body.splitlines():
        c, d = l.split("|", 1)
        lines.append(f"`{PREFIX}{c}` — {d}")
    return embed("\n".join(lines), title=f"{emoji} {name}")


class HelpView(discord.ui.View):
    def __init__(self, author_id):
        super().__init__(timeout=180)
        self.author_id = author_id
        self.select.options = [discord.SelectOption(label=n, emoji=v[0]) for n, v in CATS.items()]

    async def interaction_check(self, interaction):
        return interaction.user.id == self.author_id

    @discord.ui.select(placeholder="Choose a category...", options=[discord.SelectOption(label="x")])
    async def select(self, interaction: discord.Interaction, select: discord.ui.Select):
        await interaction.response.edit_message(embed=cat_embed(select.values[0]), view=self)


class Help(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(aliases=["h", "commands"])
    async def help(self, ctx):
        overview = "\n".join(f"{v[0]} **{n}**" for n, v in CATS.items())
        await ctx.send(embed=embed(overview + "\n\nPick a category below.", title=BRAND),
                       view=HelpView(ctx.author.id))


async def setup(bot):
    await bot.add_cog(Help(bot))

import time
from collections import defaultdict, deque
import discord
from discord.ext import commands
from utils import *

A = discord.AuditLogAction
MAP = {A.ban: ["ban"], A.kick: ["kick"], A.role_create: ["role"], A.role_delete: ["role"], A.role_update: ["role"],
       A.channel_create: ["channel"], A.channel_delete: ["channel"], A.channel_update: ["channel"],
       A.emoji_delete: ["emoji"], A.emoji_update: ["emoji"], A.webhook_create: ["webhook"], A.webhook_update: ["webhook"],
       A.bot_add: ["botadd"], A.guild_update: ["vanity"]}
INSTANT = ("vanity", "botadd", "permissions")
DEFAULT = {m: {"enabled": False, "limit": 1 if m in INSTANT else 3, "window": 60, "punish": "ban"}
           for m in ["ban", "kick", "role", "channel", "emoji", "webhook", "vanity", "botadd", "permissions"]}


async def an_check(ctx):
    if ctx.author.id in (ctx.guild.owner_id, *ctx.bot.owner_ids, *ctx.bot.store.get(ctx.guild.id, "an_admins", [])):
        return True
    raise commands.MissingPermissions(["antinuke admin"])


class Antinuke(commands.Cog):
    def __init__(self, bot):
        self.bot, self.s = bot, bot.store
        self.hits = defaultdict(deque)

    def cfg(self, gid):
        saved = self.s.get(gid, "an_cfg", {})
        return {m: {**d, **saved.get(m, {})} for m, d in DEFAULT.items()}

    def save(self, gid, c):
        self.s.set(gid, "an_cfg", c)

    @staticmethod
    def line(mod, c):
        return f"{'✅' if c['enabled'] else '❌'} **{mod}** — limit {c['limit']}/{c['window']}s · punish: {c['punish']}"

    # ---------- detection ----------
    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry):
        g, actor = entry.guild, entry.user
        if actor is None or actor.id in (self.bot.user.id, g.owner_id) or actor.id in self.bot.owner_ids:
            return
        if actor.id in self.s.get(g.id, "an_wl", []):
            return
        mods = list(MAP.get(entry.action, []))
        if "vanity" in mods and not (hasattr(entry.after, "vanity_url_code") or hasattr(entry.before, "vanity_url_code")):
            mods.remove("vanity")
        if entry.action == A.role_update:
            a, b = getattr(entry.after, "permissions", None), getattr(entry.before, "permissions", None)
            if a is not None and b is not None and dangerous(a) and not dangerous(b):
                mods.append("permissions")
        if entry.action == A.member_role_update:
            added = getattr(entry.after, "roles", None) or []
            if any((r := g.get_role(x.id)) and dangerous(r.permissions) for x in added):
                mods.append("permissions")
        c = self.cfg(g.id)
        for mod in mods:
            conf = c[mod]
            if not conf["enabled"]:
                continue
            if mod == "botadd":
                bm = g.get_member(getattr(entry.target, "id", 0))
                if bm:
                    try:
                        await bm.kick(reason="Antinuke: unauthorized bot")
                    except discord.HTTPException:
                        pass
            dq, now = self.hits[(g.id, actor.id, mod)], time.time()
            dq.append(now)
            while dq and now - dq[0] > conf["window"]:
                dq.popleft()
            if len(dq) >= conf["limit"]:
                dq.clear()
                await self.punish(g, actor, mod, conf)

    async def punish(self, g, actor, mod, conf):
        mem, how, why = g.get_member(actor.id), conf["punish"], f"Antinuke: {mod}"
        result = "failed"
        try:
            if how == "ban":
                await g.ban(actor, reason=why)
                result = "banned"
            elif how == "kick" and mem:
                await g.kick(mem, reason=why)
                result = "kicked"
            elif mem:
                rs = [r for r in dangerous_roles(mem) if r < g.me.top_role]
                if rs:
                    await mem.remove_roles(*rs, reason=why)
                result = f"stripped {len(rs)} role(s)"
        except discord.HTTPException:
            pass
        ch = g.get_channel(self.s.get(g.id, "an_log", 0))
        if ch:
            await ch.send(embed=embed(f"**{actor}** (`{actor.id}`) tripped **{mod}** → {result}.", title="🛡️ Antinuke"))

    # ---------- commands ----------
    @commands.group(invoke_without_command=True)
    @commands.check(an_check)
    async def antinuke(self, ctx):
        c = self.cfg(ctx.guild.id)
        await ctx.send(embed=embed("\n".join(self.line(m, v) for m, v in c.items()) +
                                   f"\n\nUse `{PREFIX}antinuke <module> on|off|limit N|window S|punish ban|kick|strip`",
                                   title="🛡️ Antinuke"))

    @antinuke.command()
    async def enable(self, ctx):
        c = self.cfg(ctx.guild.id)
        for v in c.values():
            v["enabled"] = True
        self.save(ctx.guild.id, c)
        await ctx.send(embed=embed("All antinuke modules enabled."))

    @antinuke.command()
    async def disable(self, ctx):
        c = self.cfg(ctx.guild.id)
        for v in c.values():
            v["enabled"] = False
        self.save(ctx.guild.id, c)
        await ctx.send(embed=embed("All antinuke modules disabled."))

    async def toggle_member(self, ctx, member, key, label):
        lst = self.s.get(ctx.guild.id, key, [])
        if member.id in lst:
            lst.remove(member.id)
            txt = f"Removed {member.mention} from {label}."
        else:
            lst.append(member.id)
            txt = f"Added {member.mention} to {label}."
        self.s.set(ctx.guild.id, key, lst)
        await ctx.send(embed=embed(txt))

    @antinuke.command()
    async def admin(self, ctx, member: discord.Member):
        if ctx.author.id not in (ctx.guild.owner_id, *ctx.bot.owner_ids):
            return await ctx.send(embed=embed("Only the server owner can manage antinuke admins."))
        await self.toggle_member(ctx, member, "an_admins", "antinuke admins")

    @antinuke.command(aliases=["wl"])
    async def whitelist(self, ctx, member: discord.Member):
        await self.toggle_member(ctx, member, "an_wl", "the whitelist")

    @commands.command()
    @commands.check(an_check)
    async def anwl(self, ctx, member: discord.Member):
        await self.toggle_member(ctx, member, "an_wl", "the whitelist")

    @antinuke.command()
    async def admins(self, ctx):
        ids = self.s.get(ctx.guild.id, "an_admins", [])
        wl = self.s.get(ctx.guild.id, "an_wl", [])
        await ctx.send(embed=embed(f"**Admins:** {' '.join(f'<@{i}>' for i in ids) or 'none'}\n"
                                   f"**Whitelist:** {' '.join(f'<@{i}>' for i in wl) or 'none'}"))

    @antinuke.command(name="list")
    async def list_(self, ctx):
        await ctx.send(embed=embed("\n".join(f"`{m}`" for m in DEFAULT), title="Modules"))

    @antinuke.command()
    async def config(self, ctx, setting: str = None, channel: discord.TextChannel = None):
        if setting == "logchannel" and channel:
            self.s.set(ctx.guild.id, "an_log", channel.id)
        log = self.s.get(ctx.guild.id, "an_log")
        staff = self.s.get(ctx.guild.id, "staff")
        await ctx.send(embed=embed(f"**Log channel:** {f'<#{log}>' if log else 'not set'}\n"
                                   f"**Staff role:** {f'<@&{staff}>' if staff else 'not set'}\n\n"
                                   f"Set log channel: `{PREFIX}antinuke config logchannel #channel`", title="Settings"))

    async def setmod(self, ctx, mod, args):
        c = self.cfg(ctx.guild.id)
        m, a = c[mod], [x.lower() for x in args]
        if not a:
            pass
        elif a[0] in ("on", "enable"):
            m["enabled"] = True
        elif a[0] in ("off", "disable"):
            m["enabled"] = False
        elif a[0] in ("limit", "window") and len(a) > 1 and a[1].isdigit():
            m[a[0]] = max(1, int(a[1]))
        elif a[0] == "punish" and len(a) > 1 and a[1] in ("ban", "kick", "strip"):
            m["punish"] = a[1]
        else:
            return await ctx.send(embed=embed("Use `on`, `off`, `limit N`, `window S` or `punish ban|kick|strip`."))
        self.save(ctx.guild.id, c)
        await ctx.send(embed=embed(self.line(mod, m)))

    @antinuke.command(name="ban")
    async def an_ban(self, ctx, *args): await self.setmod(ctx, "ban", args)

    @antinuke.command(name="kick")
    async def an_kick(self, ctx, *args): await self.setmod(ctx, "kick", args)

    @antinuke.command(name="role")
    async def an_role(self, ctx, *args): await self.setmod(ctx, "role", args)

    @antinuke.command(name="channel")
    async def an_channel(self, ctx, *args): await self.setmod(ctx, "channel", args)

    @antinuke.command(name="emoji")
    async def an_emoji(self, ctx, *args): await self.setmod(ctx, "emoji", args)

    @antinuke.command(name="webhook")
    async def an_webhook(self, ctx, *args): await self.setmod(ctx, "webhook", args)

    @antinuke.command(name="vanity")
    async def an_vanity(self, ctx, *args): await self.setmod(ctx, "vanity", args)

    @antinuke.command(name="botadd")
    async def an_botadd(self, ctx, *args): await self.setmod(ctx, "botadd", args)

    @antinuke.command(name="permissions")
    async def an_permissions(self, ctx, *args): await self.setmod(ctx, "permissions", args)

    @commands.command()
    @commands.check(an_check)
    async def bind(self, ctx, what: str, role: discord.Role):
        if what.lower() != "staff":
            return await ctx.send(embed=embed(f"Usage: `{PREFIX}bind staff @role`"))
        self.s.set(ctx.guild.id, "staff", role.id)
        await ctx.send(embed=embed(f"{role.mention} is now the staff role (full bot-command access)."))


async def setup(bot):
    await bot.add_cog(Antinuke(bot))

import asyncio
import aiohttp
import discord
from discord.ext import commands
from utils import *


class Roles(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def ok(self, ctx, role):
        if role.managed or role.is_default() or not outranks(ctx, role):
            await ctx.send(embed=embed("You can't manage that role."))
            return False
        return True

    @commands.command()
    async def roles(self, ctx):
        rs = [r.mention for r in reversed(ctx.guild.roles) if not r.is_default()]
        await ctx.send(embed=embed(" ".join(rs)[:4000] or "No roles.", title=f"Roles ({len(rs)})"))

    @commands.group(invoke_without_command=True)
    @perm("manage_roles")
    async def role(self, ctx, member: discord.Member, *, role: discord.Role):
        if not await self.ok(ctx, role):
            return
        if role in member.roles:
            await member.remove_roles(role)
            await ctx.send(embed=embed(f"Removed {role.mention} from {member.mention}."))
        else:
            await member.add_roles(role)
            await ctx.send(embed=embed(f"Added {role.mention} to {member.mention}."))

    @role.command()
    async def add(self, ctx, member: discord.Member, *, role: discord.Role):
        if await self.ok(ctx, role):
            await member.add_roles(role)
            await ctx.send(embed=embed(f"Added {role.mention} to {member.mention}."))

    @role.command()
    async def remove(self, ctx, member: discord.Member, *, role: discord.Role):
        if await self.ok(ctx, role):
            await member.remove_roles(role)
            await ctx.send(embed=embed(f"Removed {role.mention} from {member.mention}."))

    @role.command()
    async def create(self, ctx, name: str, color: discord.Colour = None):
        r = await ctx.guild.create_role(name=name, colour=color or discord.Colour.default())
        await ctx.send(embed=embed(f"Created {r.mention}."))

    @role.command()
    async def delete(self, ctx, *, role: discord.Role):
        if await self.ok(ctx, role):
            await role.delete()
            await ctx.send(embed=embed(f"Deleted **{role.name}**."))

    @role.command()
    async def rename(self, ctx, role: discord.Role, *, name: str):
        if await self.ok(ctx, role):
            await role.edit(name=name)
            await ctx.send(embed=embed(f"Renamed to {role.mention}."))

    @role.command()
    async def color(self, ctx, role: discord.Role, color: discord.Colour):
        if await self.ok(ctx, role):
            await role.edit(colour=color)
            await ctx.send(embed=embed(f"Recolored {role.mention}."))

    @role.command()
    async def hoist(self, ctx, *, role: discord.Role):
        if await self.ok(ctx, role):
            await role.edit(hoist=not role.hoist)
            await ctx.send(embed=embed(f"Hoist {'on' if not role.hoist else 'off'} for {role.mention}."))

    @role.command()
    async def icon(self, ctx, role: discord.Role, url: str = None):
        if not await self.ok(ctx, role):
            return
        url = url or (ctx.message.attachments[0].url if ctx.message.attachments else None)
        if not url:
            return await ctx.send(embed=embed("Attach an image or give a URL."))
        async with aiohttp.ClientSession() as s, s.get(url) as r:
            data = await r.read()
        await role.edit(display_icon=data)
        await ctx.send(embed=embed(f"Updated icon for {role.mention}."))

    async def bulk(self, ctx, role, pred):
        if not await self.ok(ctx, role):
            return
        targets = [m for m in ctx.guild.members if pred(m) and role not in m.roles]
        msg = await ctx.send(embed=embed(f"Giving {role.mention} to {len(targets)} members…"))
        for m in targets:
            try:
                await m.add_roles(role)
            except discord.HTTPException:
                pass
            await asyncio.sleep(0.35)
        await msg.edit(embed=embed(f"Done. Gave {role.mention} to {len(targets)} members."))

    @role.command(name="all")
    async def all_(self, ctx, *, role: discord.Role):
        await self.bulk(ctx, role, lambda m: True)

    @role.command()
    async def humans(self, ctx, *, role: discord.Role):
        await self.bulk(ctx, role, lambda m: not m.bot)

    @role.command()
    async def bots(self, ctx, *, role: discord.Role):
        await self.bulk(ctx, role, lambda m: m.bot)

    @role.command()
    async def info(self, ctx, *, role: discord.Role):
        perms = ", ".join(n.replace("_", " ") for n, v in role.permissions if v) or "none"
        await ctx.send(embed=embed(f"**ID:** {role.id}\n**Color:** {role.color}\n**Members:** {len(role.members)}\n"
                                   f"**Position:** {role.position}\n**Hoisted:** {role.hoist}\n"
                                   f"**Created:** <t:{int(role.created_at.timestamp())}:R>\n**Perms:** {perms}"[:4000],
                                   title=role.name, color=role.color.value or 0x4F7CFF))

    @commands.command()
    async def inrole(self, ctx, *, role: discord.Role):
        ms = [m.mention for m in role.members]
        await ctx.send(embed=embed(" ".join(ms)[:4000] or "Nobody.", title=f"{role.name} ({len(ms)})"))


async def setup(bot):
    await bot.add_cog(Roles(bot))

import re
import discord
from discord.ext import commands
from utils import *

URL = re.compile(r"https?://\S+|discord\.gg/\S+", re.I)
EMOJI = re.compile(r"<a?:\w+:\d+>|[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def is_img(m):
    return any((a.content_type or "").startswith("image") for a in m.attachments) or any(e.type == "image" for e in m.embeds)


class Purge(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def run(self, ctx, limit, check=None, **kw):
        limit = max(1, min(limit, 1000))
        try:
            await ctx.message.delete()
        except discord.HTTPException:
            pass
        deleted = await ctx.channel.purge(limit=limit, check=check or (lambda m: True), **kw)
        await ctx.send(embed=embed(f"Deleted {len(deleted)} messages."), delete_after=4)

    @commands.group(invoke_without_command=True)
    @perm("manage_messages")
    async def purge(self, ctx, limit: int = 50):
        await self.run(ctx, limit)

    @purge.command()
    async def bots(self, ctx, limit: int = 50):
        await self.run(ctx, limit, lambda m: m.author.bot)

    @commands.command()
    @perm("manage_messages")
    async def bc(self, ctx, limit: int = 50):
        await self.run(ctx, limit, lambda m: m.author.bot or m.content.startswith(PREFIX))

    @purge.command()
    async def humans(self, ctx, limit: int = 50):
        await self.run(ctx, limit, lambda m: not m.author.bot)

    @purge.command()
    async def links(self, ctx, limit: int = 50):
        await self.run(ctx, limit, lambda m: bool(URL.search(m.content)))

    @purge.command()
    async def images(self, ctx, limit: int = 50):
        await self.run(ctx, limit, is_img)

    @purge.command()
    async def files(self, ctx, limit: int = 50):
        await self.run(ctx, limit, lambda m: bool(m.attachments))

    @purge.command()
    async def embeds(self, ctx, limit: int = 50):
        await self.run(ctx, limit, lambda m: bool(m.embeds))

    @purge.command()
    async def emoji(self, ctx, limit: int = 50):
        await self.run(ctx, limit, lambda m: bool(EMOJI.search(m.content)))

    @purge.command()
    async def stickers(self, ctx, limit: int = 50):
        await self.run(ctx, limit, lambda m: bool(m.stickers))

    @purge.command()
    async def reactions(self, ctx, limit: int = 50):
        n = 0
        async for m in ctx.channel.history(limit=max(1, min(limit, 500))):
            if m.reactions:
                try:
                    await m.clear_reactions()
                    n += 1
                except discord.HTTPException:
                    pass
        await ctx.send(embed=embed(f"Cleared reactions on {n} messages."), delete_after=4)

    @purge.command()
    async def mentions(self, ctx, limit: int = 50):
        await self.run(ctx, limit, lambda m: bool(m.mentions or m.role_mentions or m.mention_everyone))

    @purge.command()
    async def webhooks(self, ctx, limit: int = 50):
        await self.run(ctx, limit, lambda m: m.webhook_id is not None)

    @purge.command()
    async def contains(self, ctx, text: str, limit: int = 50):
        await self.run(ctx, limit, lambda m: text.lower() in m.content.lower())

    @purge.command()
    async def startswith(self, ctx, text: str, limit: int = 50):
        await self.run(ctx, limit, lambda m: m.content.lower().startswith(text.lower()))

    @purge.command()
    async def endswith(self, ctx, text: str, limit: int = 50):
        await self.run(ctx, limit, lambda m: m.content.lower().endswith(text.lower()))

    @purge.command()
    async def after(self, ctx, message_id: int):
        await self.run(ctx, 1000, after=discord.Object(message_id))

    @purge.command()
    async def before(self, ctx, message_id: int, limit: int = 50):
        await self.run(ctx, limit, before=discord.Object(message_id))

    @purge.command()
    async def between(self, ctx, first_id: int, second_id: int):
        lo, hi = sorted((first_id, second_id))
        await self.run(ctx, 1000, after=discord.Object(lo), before=discord.Object(hi))

    @purge.command()
    async def upto(self, ctx, message_id: int):
        await self.run(ctx, 1000, after=discord.Object(message_id - 1))


async def setup(bot):
    await bot.add_cog(Purge(bot))

DISCORD_TOKEN=your-bot-token-here
PREFIX=,
# comma-separated Discord user IDs who always have full access (you)
OWNER_IDS=123456789012345678
# where the sqlite file lives (point at a volume on Railway/Fly)
# leave DB_PATH empty to keep data.db next to bot.py
DB_PATH=
# Replit only: set to 1 to serve a tiny page for an uptime pinger
KEEP_ALIVE=
# optional, only for ,img (Google Custom Search)
GOOGLE_API_KEY=
GOOGLE_CSE_ID=
# set to 0 if you do NOT want the bot to create the reward roles by itself
AUTO_SETUP=1
# Replit / any host: PostgreSQL connection string. Leave empty to use the local data.db file.
DATABASE_URL=

.env
data.db
__pycache__/
*.pyc

"""Rank badges + coloured progress bars for ,stats.

Tiers (rank -> colour). Only the top 100 get a badge image; everyone else gets the blue bar.
Edit TIERS to change colours or cut-offs: (highest rank in the tier, name, hex).
After changing a colour run `python badges.py` to rebuild the bars in assets/bars/.
"""
import functools, io, os

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, "assets", "fonts", "DejaVuSans-Bold.ttf")
BARS = os.path.join(HERE, "assets", "bars")

TIERS = [(1, "gold", 0xFFD700), (3, "silver", 0xD4D4D8), (5, "red", 0xF87171), (10, "sky", 0x38BDF8),
         (25, "purple", 0xA78BFA), (50, "green", 0x4ADE80), (100, "slate", 0x94A3B8)]
DEFAULT = ("blue", 0x3B82F6)  # rank 101+ or unranked: blue bar, no badge
KEEP = ("gold", "slate", "purple", "blue")  # bars that are your own files, never regenerated


def tier(rank):
    """-> (name, hex). rank None / >100 -> blue."""
    if rank:
        for top, name, col in TIERS:
            if rank <= top:
                return name, col
    return DEFAULT


def bar_path(name):
    p = os.path.join(BARS, f"{name}.gif")
    return p if os.path.exists(p) else os.path.join(HERE, "assets", "bar.gif")


def _rgb(col):
    return (col >> 16) & 255, (col >> 8) & 255, col & 255


@functools.lru_cache(maxsize=512)
def combo_png(call_rank, msg_rank):
    """256x256 transparent PNG like the original: CALL = round badge, MSG = phone badge, labels on top.
    Either side can be None (then the other one is centred)."""
    from PIL import Image, ImageDraw, ImageFont
    S, N = 4, 256
    img = Image.new("RGBA", (N * S, N * S), (0, 0, 0, 0))
    sides = [s for s in (("CALL", call_rank, "circle"), ("MSG", msg_rank, "phone")) if s[1]]
    centers = [66, 191] if len(sides) == 2 else [128]
    label_font = ImageFont.truetype(FONT, 22 * S)
    for (name, rank, shape), cx in zip(sides, centers):
        rgb = _rgb(tier(rank if rank <= 100 else None)[1])
        d = ImageDraw.Draw(img)
        # spaced-out label above the badge
        gap = 1 * S
        widths = [d.textlength(ch, font=label_font) for ch in name]
        x = cx * S - (sum(widths) + gap * (len(name) - 1)) / 2
        for ch, w in zip(name, widths):
            d.text((x, 24 * S), ch, font=label_font, fill=(226, 232, 240, 255), anchor="lm")
            x += w + gap
        if shape == "circle":
            d.ellipse(((cx - 52) * S, 50 * S, (cx + 52) * S, 154 * S), fill=rgb + (255,))
            cy, maxw = 103, 92
        else:
            d.rounded_rectangle(((cx - 41) * S, 47 * S, (cx + 41) * S, 143 * S), 24 * S, fill=rgb + (255,))
            pill = Image.new("L", img.size, 0)  # see-through speaker slot like the original
            ImageDraw.Draw(pill).rounded_rectangle(((cx - 18) * S, 56 * S, (cx + 18) * S, 64 * S), 4 * S, fill=255)
            img.paste((249, 249, 255, 49), (0, 0), pill)
            d = ImageDraw.Draw(img)
            cy, maxw = 106, 76
        text = f"#{rank}" if rank < 10000 else f"#{rank // 1000}k"
        size = 84 * S
        while size > 12 * S:
            f = ImageFont.truetype(FONT, size)
            if d.textlength(text, font=f) <= maxw * S:
                break
            size -= 2 * S
        dark = tuple(int(c * 0.55) for c in rgb)
        d.text((cx * S, (cy + 2) * S), text, font=f, fill=dark + (140,), anchor="mm")  # keeps white readable on gold/silver
        d.text((cx * S, cy * S), text, font=f, fill=(255, 255, 255, 255), anchor="mm")
    out = io.BytesIO()
    img.resize((N, N), Image.LANCZOS).save(out, "PNG")
    return out.getvalue()


def build_bars():
    """Regenerate assets/bars/*.gif (all 8 animated frames) by tinting the slate bar. KEEP bars are left alone."""
    from PIL import Image, ImageSequence
    src = Image.open(os.path.join(BARS, "slate.gif"))
    frames = [f.convert("RGB").copy() for f in ImageSequence.Iterator(src)]
    ref = 0.299 * 148 + 0.587 * 161 + 0.114 * 180  # luma of the slate body
    for name, col in [(t[1], t[2]) for t in TIERS] + [DEFAULT]:
        if name in KEEP:
            continue
        rgb = _rgb(col)
        outs = []
        for fr in frames:
            px = fr.load()
            new = Image.new("RGB", fr.size)
            npx = new.load()
            for y in range(fr.size[1]):
                for x in range(fr.size[0]):
                    r, g, b = px[x, y]
                    k = (0.299 * r + 0.587 * g + 0.114 * b) / ref
                    npx[x, y] = tuple(min(255, int(c * k)) for c in rgb)
            outs.append(new.quantize(colors=128, method=Image.Quantize.MEDIANCUT))
        outs[0].save(os.path.join(BARS, f"{name}.gif"), save_all=True, append_images=outs[1:],
                     duration=90, loop=0, disposal=2, optimize=False)


if __name__ == "__main__":
    build_bars()
    print("bars rebuilt")

import logging, os, time
import discord
from discord.ext import commands
from store import Store
from utils import PREFIX, embed

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bot")
HERE = os.path.dirname(os.path.abspath(__file__))


class Bot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix=commands.when_mentioned_or(PREFIX),
            intents=discord.Intents.all(),
            help_command=None,
            case_insensitive=True,
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True),
        )
        self.store = Store()
        self.started = time.time()
        self.owner_ids = {int(x) for x in os.getenv("OWNER_IDS", "").split(",") if x.strip().isdigit()}

    async def setup_hook(self):
        for f in sorted(os.listdir(os.path.join(HERE, "cogs"))):
            if f.endswith(".py") and not f.startswith("_"):
                await self.load_extension(f"cogs.{f[:-3]}")
                log.info("loaded %s", f)
        self.add_check(self.global_check)
        if os.getenv("KEEP_ALIVE"):  # tiny web page so an uptime pinger (e.g. UptimeRobot) can hit it on Replit
            from aiohttp import web
            app = web.Application()
            app.router.add_get("/", lambda r: web.Response(text="ok"))
            runner = web.AppRunner(app)
            await runner.setup()
            await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "8080"))).start()
            log.info("keep-alive page on port %s", os.getenv("PORT", "8080"))

    async def global_check(self, ctx):
        if not ctx.guild:
            return False
        off = self.store.get(ctx.guild.id, "disabled", [])
        root = (ctx.command.root_parent or ctx.command).name
        if ctx.command.qualified_name in off or root in off:
            return False
        # Make sure a group's checks (e.g. ,purge / ,antinuke / ,role permissions) also protect its subcommands.
        for parent in ctx.command.parents:
            for pred in parent.checks:
                if not await discord.utils.maybe_coroutine(pred, ctx):
                    return False
        return True

    async def on_ready(self):
        await self.change_presence(activity=discord.Game(f"{PREFIX}help"))
        log.info("Logged in as %s (%s guilds)", self.user, len(self.guilds))

    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return
        c = message.content
        if c.startswith(PREFIX):
            parts = c[len(PREFIX):].split(maxsplit=1)
            al = self.store.get(message.guild.id, "aliases", {})
            if parts and parts[0].lower() in al:
                message.content = PREFIX + al[parts[0].lower()] + (" " + parts[1] if len(parts) > 1 else "")
        await self.process_commands(message)

    async def on_command_error(self, ctx, err):
        err = getattr(err, "original", err)
        if isinstance(err, commands.CommandNotFound):
            return
        if isinstance(err, commands.MissingPermissions):
            msg = "You don't have permission to use that."
        elif isinstance(err, commands.CheckFailure):
            return
        elif isinstance(err, commands.MissingRequiredArgument):
            msg = f"Missing `{err.param.name}`. Usage: `{PREFIX}{ctx.command.qualified_name} {ctx.command.signature}`"
        elif isinstance(err, (commands.BadArgument, commands.BadUnionArgument, commands.UserInputError)):
            msg = str(err)
        elif isinstance(err, discord.Forbidden):
            msg = "I can't do that — missing permissions or my role is too low."
        else:
            log.exception("command error", exc_info=err)
            msg = "Something went wrong."
        try:
            await ctx.send(embed=embed(msg), delete_after=15)
        except discord.HTTPException:
            pass


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("Set DISCORD_TOKEN in .env")
    Bot().run(token)

worker: python bot.py

# Mille — Security / Moderation / Voice bot

discord.py 2.4+, Python 3.10+. Prefix `,` (change in `.env`).

## 1. Create the bot
# 1. https://discord.com/developers/applications → New Application → Bot → copy the token.
2. Under Bot, turn ON all three **Privileged Gateway Intents** (Presence, Server Members, Message Content).
3. Invite it with the **Administrator** permission, and drag its role to the TOP of your role list
   (role hierarchy is what lets it ban, jail, strip, and restore).

## 2. Run it
```
pip install -r requirements.txt
cp .env.example .env     # fill in DISCORD_TOKEN and OWNER_IDS (your user ID)
python bot.py
```

## 3. First-time setup in your server
```
,setupmute            creates Muted / Image Muted / Reaction Muted / Jailed + #jail
,startup              creates the Join-to-Create VC
,setupunmute          creates the Unmute Me VC
,vcroles setup        creates the 3 VC roles: vc premium / vc boss / vc god (no colour)
,antinuke config logchannel #logs
,antinuke enable      turns every antinuke module on (tune with ,antinuke ban limit 2 etc.)
,bind staff @Staff    gives a role full bot-command access
,doctor               checks permissions, intents, DB
```

## VC roles (only three)
`vc premium`, `vc boss`, `vc god` (no colour). Help embeds: `,premium`, `,boss`, `,god` (God also gets the control panel with buttons).
`,vcroles setup` creates them, or `,vcroles set premium|boss|god @role` to use roles you already have.

## Call-hour rewards (`,stats` / `,lb` / `,ladder`)
Call time is counted every minute for anyone in a voice channel (AFK channel excluded); "today" uses UTC.
Set the ladder to match your server, e.g.:
```
,ladder calls 15 @mod
,ladder calls 24 @hierarchy
,ladder calls 40 @arch
,ladder calls 60 @warlord
,ladder calls 100 earn $$$ button
,ladder calls 150 @star
,ladder calls 225 @shield
,ladder messages 1000 @Pics
```
Month-end rank rewards default to your VC tier roles (#1 God $500, #2-3 Boss $150, #4-5 Premium $50).
# Change them with `,ladder rank 2 3 @role $150`. They're given on the 1st (UTC) by total call hours, or run `,ladder award` to do it now.
Roles the ladder gives at month end are taken back at the next month end; roles you sold/granted yourself are never touched.
`,stats` shows a CALL (round) + MSG (phone) badge image for anyone in the top 100 of calls or chat, and the bar under it changes colour:
#1 gold · #2-3 silver · #4-5 red · #6-10 sky blue · #11-25 purple · #26-50 green · #51-100 slate · 101+ blue (no badge).
Edit `TIERS` in `badges.py` to change cut-offs/colours, then run `python badges.py` to rebuild the bars in `assets/bars/`.
The bot comes with the roles: on first start (or when it joins a server) it creates them with no colour and fills the ladder
(turn off with `AUTO_SETUP=0`; `,ladder preset` does it again by hand). Month-end top 10: #1 vc god, #2-3 vc boss, #4-10 vc premium. Change the bot name with `BRAND=` in `.env`.

## Running on Replit (Core + Deployment, 24/7)
1. Upload the zip, then in the **Shell**: `unzip webackhome.zip`, then
   `pip install -r webackhome/requirements.txt -r webackhome/requirements-postgres.txt`
2. **Tools -> Database -> PostgreSQL**: create one. Replit adds `DATABASE_URL` to your Secrets by itself.
   (Deployments forget files the app writes, so the bot saves everything in this database instead of `data.db`.)
3. **Tools -> Secrets**: add `DISCORD_TOKEN`, `OWNER_IDS`, and `KEEP_ALIVE=1` (gives the deployment a web port to check).
4. Set the Run command to `python webackhome/bot.py`, press Run once to test.
5. **Deploy -> Reserved VM** (smallest size is fine), same run command, publish. Make sure the secrets above are on the deployment.
6. In Discord run `,doctor`: it should say `database writable (postgres)`.
   The deployed bot uses the production database. I believe Replit keeps dev and production databases separate, so after
   the first deploy run your setup commands again in the server (`,setupmute`, `,startup`, `,antinuke enable`...).
7. If login fails with 429 / "rate limited", run `kill 1` in the Shell for a new IP.

## 4. Hosting 24/7
- **Railway / Render**: push this folder to GitHub, create a *worker* service (Procfile included),
  add env vars from `.env.example`. Add a volume and set `DB_PATH=/data/data.db` so settings survive redeploys.
- **VPS**: `nohup python bot.py &` or a systemd service.

## Notes / behaviors worth knowing
- Antinuke watches the audit log (needs View Audit Log). Server owner, `OWNER_IDS`, whitelisted users,
  and the bot itself are exempt. Modules start OFF until `,antinuke enable`.
- `,accept` gives the `,autorole` join roles; bots cannot bypass Discord's own rules-screening.
- `,load` + `,confirm` wipes ALL channels and roles then rebuilds from the backup. Owner only.
  Members' roles are not restored unless `,autorole restore` was on when they left.
- VC Premium's "bypass user limit" needs the Move Members permission on that role (not auto-granted, on purpose).
- `,img` needs `GOOGLE_API_KEY` + `GOOGLE_CSE_ID` (Google Custom Search). Everything else works without keys.
- Extras: `,vc unfollow|unstuck|unmute|strip|nuke`, `,restoreroles`, `,antinuke enable|disable`, `,shop`, `,grant`, `,revoke`, `,promo`.

discord.py>=2.4.0
python-dotenv>=1.0.0
aiohttp>=3.9.0
Pillow>=10.0.0

psycopg2-binary>=2.9

"""Tiny JSON key-value store. scope = guild id (or 'global').

Backend: PostgreSQL when DATABASE_URL is set (Replit Deployments don't keep files, so use this there),
otherwise a local SQLite file. Reads are served from memory; with Postgres, writes go to a background thread
so a slow network database never freezes the bot.
"""
import atexit, json, logging, os, queue, sqlite3, threading, time

log = logging.getLogger("store")
MISSING = None


class Store:
    def __init__(self, path=None):
        self.lock = threading.RLock()
        self.cache = {}
        self.url = os.getenv("DATABASE_URL") or ""
        self.pg = self.url.startswith(("postgres://", "postgresql://"))
        self.backend = "postgres" if self.pg else "sqlite"
        self.P = "%s" if self.pg else "?"
        if self.pg:
            self._connect()
            self.q = queue.Queue()
            threading.Thread(target=self._worker, daemon=True).start()
            atexit.register(self.drain, 5)
        else:
            path = path or os.getenv("DB_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.db")
            self.conn = sqlite3.connect(path, check_same_thread=False)
        self._exec("CREATE TABLE IF NOT EXISTS kv (scope TEXT, key TEXT, value TEXT, PRIMARY KEY (scope, key))")

    # ---------- plumbing ----------
    def _connect(self):
        import psycopg2  # pip install psycopg2-binary
        self.conn = psycopg2.connect(self.url)
        self.conn.autocommit = True

    def _exec(self, sql, params=(), fetch=None):
        sql = sql.replace("?", self.P)
        for attempt in (1, 2):
            try:
                with self.lock:
                    cur = self.conn.cursor()
                    cur.execute(sql, params)
                    out = cur.fetchone() if fetch == "one" else cur.fetchall() if fetch == "all" else None
                    cur.close()
                    if not self.pg:
                        self.conn.commit()
                    return out
            except Exception:
                if not self.pg or attempt == 2:
                    raise
                with self.lock:
                    self._connect()  # connection dropped: reconnect once and retry

    def _worker(self):
        while True:
            sql, params = self.q.get()
            try:
                for tries in range(5):
                    try:
                        self._exec(sql, params)
                        break
                    except Exception as e:
                        log.warning("db write failed (%s), retrying", e)
                        time.sleep(2)
                else:
                    log.error("db write dropped: %s", sql)
            finally:
                self.q.task_done()

    def drain(self, timeout=10):
        """Wait for queued writes (Postgres only)."""
        if self.pg:
            end = time.time() + timeout
            while self.q.unfinished_tasks and time.time() < end:
                time.sleep(0.05)

    def _write(self, sql, params):
        if self.pg:
            self.q.put((sql, params))
        else:
            self._exec(sql, params)

    # ---------- API ----------
    def get(self, scope, key, default=None):
        k = (str(scope), key)
        with self.lock:
            if k not in self.cache:
                row = self._exec("SELECT value FROM kv WHERE scope=? AND key=?", k, "one")
                self.cache[k] = row[0] if row else MISSING
            v = self.cache[k]
        return default if v is MISSING else json.loads(v)  # fresh copy every time, so callers can mutate it

    def set(self, scope, key, value):
        k, v = (str(scope), key), json.dumps(value)
        with self.lock:
            self.cache[k] = v
        self._write("INSERT INTO kv (scope, key, value) VALUES (?, ?, ?) "
                    "ON CONFLICT (scope, key) DO UPDATE SET value = EXCLUDED.value", (k[0], k[1], v))

    def delete(self, scope, key):
        k = (str(scope), key)
        with self.lock:
            self.cache[k] = MISSING
        self._write("DELETE FROM kv WHERE scope=? AND key=?", k)

    def items(self, scope, prefix=""):
        self.drain()
        rows = self._exec("SELECT key, value FROM kv WHERE scope=? AND key LIKE ?", (str(scope), prefix + "%"), "all")
        return [(k, json.loads(v)) for k, v in rows]

    def keys(self, scope, prefix=""):
        return [k for k, _ in self.items(scope, prefix)]

import os, re, time
import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
PREFIX = os.getenv("PREFIX", ",")
BRAND = os.getenv("BRAND", "Mille")
FOOT = f"{BRAND} • Prefix: {PREFIX}"
GREY = 0x8E9297
PO = discord.PermissionOverwrite
DANGEROUS = ["administrator", "manage_guild", "manage_roles", "manage_channels", "ban_members",
             "kick_members", "manage_webhooks", "mention_everyone", "manage_expressions", "moderate_members"]


def embed(desc, title=None, color=0x4F7CFF):
    e = discord.Embed(title=title, description=desc, color=color)
    e.set_footer(text=FOOT)
    return e


def parse_duration(s):
    m = re.fullmatch(r"(\d+)([smhdw])", (s or "").lower().strip())
    return int(m[1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[m[2]] if m else None


def dangerous(perms):
    return any(getattr(perms, p, False) for p in DANGEROUS)


def dangerous_roles(member):
    return [r for r in member.roles if not r.is_default() and not r.managed and dangerous(r.permissions)]


def is_staff(bot, member):
    g = member.guild
    if member.id == g.owner_id or member.id in bot.owner_ids:
        return True
    if member.id in bot.store.get(g.id, "an_admins", []) or member.id in bot.store.get(g.id, "bot_admins", []):
        return True
    sr = bot.store.get(g.id, "staff")
    return bool(sr and any(r.id == sr for r in member.roles))


def has_perm(bot, member, perm):
    p = member.guild_permissions
    if p.administrator or is_staff(bot, member) or getattr(p, perm, False):
        return True
    fp = bot.store.get(member.guild.id, "fakeperms", {})
    return any(perm in fp.get(str(r.id), []) or "administrator" in fp.get(str(r.id), []) for r in member.roles)


def perm(name):
    async def pred(ctx):
        if ctx.guild and has_perm(ctx.bot, ctx.author, name):
            return True
        raise commands.MissingPermissions([name])
    return commands.check(pred)


def outranks(ctx, target):
    a, g = ctx.author, ctx.guild
    if a.id == g.owner_id or a.id in ctx.bot.owner_ids:
        return True
    if getattr(target, "id", 0) == g.owner_id:
        return False
    return a.top_role > getattr(target, "top_role", target)


def log_mod(bot, guild, user_id, mod_id, action, reason):
    k = f"mh:{user_id}"
    h = bot.store.get(guild.id, k, [])
    h.append({"a": action, "m": mod_id, "r": reason, "t": int(time.time())})
    bot.store.set(guild.id, k, h[-100:])
    st = bot.store.get(guild.id, "modstats", {})
    s = st.setdefault(str(mod_id), {})
    s[action] = s.get(action, 0) + 1
    bot.store.set(guild.id, "modstats", st)


async def done(ctx, action, user, text, reason=None):
    """Send the action confirmation, honoring a custom ,invoke message."""
    tpl = ctx.bot.store.get(ctx.guild.id, "invoke", {}).get(action)
    if tpl:
        for k, v in {"{user}": getattr(user, "mention", str(user)), "{mod}": ctx.author.mention,
                     "{reason}": reason or "none", "{server}": ctx.guild.name}.items():
            tpl = tpl.replace(k, v)
        text = tpl
    await ctx.send(embed=embed(text))
