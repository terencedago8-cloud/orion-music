import discord
from discord.ext import commands
from discord import app_commands
import asyncio
import yt_dlp
import os
import random
import json
from collections import defaultdict, deque
from datetime import datetime, timedelta

# ─────────────────────────────────────────────
#  Configuration
# ─────────────────────────────────────────────
TOKEN = os.getenv("DISCORD_TOKEN", "VOTRE_TOKEN_ICI")

intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ─────────────────────────────────────────────
#  Constantes radio
# ─────────────────────────────────────────────
RADIO_STATIONS = {
    "nrj": {
        "url": "https://scdn.nrjaudio.fm/adwz1/fr/30001/mp3_128.mp3",
        "name": "NRJ",
        "emoji": "🔥",
    },
    "funradio": {
        "url": "https://streaming.radio.funradio.fr/fun-1-44-128",
        "name": "Fun Radio",
        "emoji": "🎉",
    },
    "skyrock": {
        "url": "https://icecast.skyrock.net/s/natio_mp3_128k",
        "name": "Skyrock",
        "emoji": "🌟",
    },
    "nostalgie": {
        "url": "https://scdn.nrjaudio.fm/adwz1/fr/30153/mp3_128.mp3",
        "name": "Nostalgie",
        "emoji": "🎸",
    },
}

# ─────────────────────────────────────────────
#  Options yt-dlp
# ─────────────────────────────────────────────
YDL_OPTS = {
    "format": "bestaudio/best",
    "outtmpl": "%(extractor)s-%(id)s-%(title)s.%(ext)s",
    "restrictfilenames": True,
    "noplaylist": True,
    "nocheckcertificate": True,
    "ignoreerrors": False,
    "logerror": True,
    "quiet": True,
    "no_warnings": True,
    "default_search": "auto",
    "source_address": "0.0.0.0",
}

FFMPEG_OPTS = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    "options": "-vn",
}

# ─────────────────────────────────────────────
#  État global par serveur
# ─────────────────────────────────────────────
class GuildState:
    def __init__(self):
        self.queue: deque = deque()
        self.current = None
        self.volume: float = 0.5
        self.loop: bool = False
        self.loop_queue: bool = False
        self.autoplay: bool = False
        self.is_radio: bool = False
        self.effects: dict = {
            "bassboost": False,
            "nightcore": False,
            "echo": False,
            "karaoke": False,
            "speed": 1.0,
            "reverb": False,
        }
        self.play_history: list = []
        self.play_counts: dict = {}
        self.total_duration: int = 0
        self.songs_played: int = 0

guild_states: dict[int, GuildState] = defaultdict(GuildState)

# ─────────────────────────────────────────────
#  Playlists & Favoris (JSON persistant)
# ─────────────────────────────────────────────
PLAYLISTS_FILE = "playlists.json"
FAVORITES_FILE = "favorites.json"

def load_json(path: str) -> dict:
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_json(path: str, data: dict):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

playlists_db: dict = load_json(PLAYLISTS_FILE)
favorites_db: dict = load_json(FAVORITES_FILE)

# ─────────────────────────────────────────────
#  Utilitaires audio
# ─────────────────────────────────────────────
async def fetch_track(query: str) -> dict | None:
    """Cherche une piste via yt-dlp et retourne ses infos."""
    loop = asyncio.get_event_loop()
    with yt_dlp.YoutubeDL(YDL_OPTS) as ydl:
        try:
            if not query.startswith("http"):
                query = f"ytsearch:{query}"
            info = await loop.run_in_executor(
                None, lambda: ydl.extract_info(query, download=False)
            )
            if "entries" in info:
                info = info["entries"][0]
            return {
                "url": info["url"],
                "title": info.get("title", "Titre inconnu"),
                "duration": info.get("duration", 0),
                "thumbnail": info.get("thumbnail", ""),
                "webpage_url": info.get("webpage_url", ""),
                "uploader": info.get("uploader", "Inconnu"),
            }
        except Exception as e:
            print(f"[yt-dlp] Erreur : {e}")
            return None


def get_ffmpeg_opts(state: GuildState) -> dict:
    """Construit les options FFmpeg selon les effets actifs."""
    filters = []
    if state.effects["bassboost"]:
        filters.append("bass=g=15:f=110:w=0.3")
    if state.effects["nightcore"]:
        filters.append("asetrate=48000*1.25,aresample=48000")
    if state.effects["echo"]:
        filters.append("aecho=0.8:0.9:1000:0.3")
    if state.effects["karaoke"]:
        filters.append("pan=stereo|c0=c0-c1|c1=c1-c0")
    if state.effects["reverb"]:
        filters.append("aecho=0.8:0.88:60:0.4")
    speed = state.effects["speed"]
    if speed != 1.0:
        filters.append(f"atempo={speed}")

    opts = dict(FFMPEG_OPTS)
    if filters:
        opts["options"] = f"-vn -af {','.join(filters)}"
    return opts


async def play_next(guild_id: int, voice_client: discord.VoiceClient):
    """Lance la prochaine piste de la file."""
    state = guild_states[guild_id]

    if state.loop and state.current:
        track = state.current
    elif state.queue:
        track = state.queue.popleft()
        if state.loop_queue:
            state.queue.append(track)
    elif state.autoplay and state.play_history:
        last = state.play_history[-1]
        new = await fetch_track(f"musique similaire à {last['title']}")
        track = new if new else None
    else:
        state.current = None
        return

    state.current = track
    state.play_history.append(track)
    state.songs_played += 1
    state.total_duration += track.get("duration", 0)
    state.play_counts[track["title"]] = state.play_counts.get(track["title"], 0) + 1

    source = discord.FFmpegPCMAudio(
        track["url"], **get_ffmpeg_opts(state)
    )
    source = discord.PCMVolumeTransformer(source, volume=state.volume)

    def after_play(error):
        if error:
            print(f"[Lecteur] Erreur : {error}")
        fut = asyncio.run_coroutine_threadsafe(
            play_next(guild_id, voice_client), bot.loop
        )
        try:
            fut.result()
        except Exception as e:
            print(f"[after_play] {e}")

    voice_client.play(source, after=after_play)


def fmt_duration(seconds: int) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


async def ensure_voice(interaction: discord.Interaction) -> discord.VoiceClient | None:
    """Vérifie que l'utilisateur est en vocal et rejoint si nécessaire."""
    if not interaction.user.voice:
        await interaction.response.send_message(
            "❌ Tu dois être dans un salon vocal !", ephemeral=True
        )
        return None
    vc = interaction.guild.voice_client
    if not vc:
        vc = await interaction.user.voice.channel.connect()
    elif vc.channel != interaction.user.voice.channel:
        await vc.move_to(interaction.user.voice.channel)
    return vc


def orion_embed(title: str, description: str = "", color: int = 0x7B2FBE) -> discord.Embed:
    embed = discord.Embed(title=title, description=description, color=color)
    embed.set_footer(text="Orion Music 🌌")
    return embed

# ─────────────────────────────────────────────
#  ÉVÉNEMENTS
# ─────────────────────────────────────────────
@bot.event
async def on_ready():
    print(f"✅ Orion Music connecté en tant que {bot.user}")
    try:
        synced = await bot.tree.sync()
        print(f"✅ {len(synced)} commandes slash synchronisées.")
    except Exception as e:
        print(f"❌ Erreur sync : {e}")
    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.listening, name="🎵 /play pour de la musique"
        )
    )

# ─────────────────────────────────────────────
#  🎵 MUSIQUE
# ─────────────────────────────────────────────
@bot.tree.command(name="play", description="🎵 Lance une musique (titre ou URL YouTube)")
@app_commands.describe(query="Titre de la chanson ou URL YouTube")
async def play(interaction: discord.Interaction, query: str):
    await interaction.response.defer()
    vc = await ensure_voice(interaction)
    if not vc:
        return

    state = guild_states[interaction.guild_id]
    state.is_radio = False

    track = await fetch_track(query)
    if not track:
        await interaction.followup.send("❌ Impossible de trouver cette musique.", ephemeral=True)
        return

    if vc.is_playing() or vc.is_paused():
        state.queue.append(track)
        embed = orion_embed(
            "➕ Ajouté à la file",
            f"**{track['title']}**\n⏱️ `{fmt_duration(track['duration'])}`\n📍 Position : #{len(state.queue)}",
        )
        embed.set_thumbnail(url=track["thumbnail"])
        await interaction.followup.send(embed=embed)
    else:
        state.queue.append(track)
        await play_next(interaction.guild_id, vc)
        embed = orion_embed(
            "▶️ Lecture en cours",
            f"**{track['title']}**\n⏱️ `{fmt_duration(track['duration'])}`\n👤 {track['uploader']}",
            color=0x2ECC71,
        )
        embed.set_thumbnail(url=track["thumbnail"])
        if track["webpage_url"]:
            embed.add_field(name="🔗 Lien", value=f"[YouTube]({track['webpage_url']})", inline=False)
        await interaction.followup.send(embed=embed)


@bot.tree.command(name="pause", description="⏸️ Met la musique en pause")
async def pause(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc and vc.is_playing():
        vc.pause()
        await interaction.response.send_message(embed=orion_embed("⏸️ Pause", "La musique est en pause."))
    else:
        await interaction.response.send_message("❌ Aucune musique en cours.", ephemeral=True)


@bot.tree.command(name="resume", description="▶️ Reprend la musique")
async def resume(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc and vc.is_paused():
        vc.resume()
        await interaction.response.send_message(embed=orion_embed("▶️ Reprise", "Lecture reprise !"))
    else:
        await interaction.response.send_message("❌ La musique n'est pas en pause.", ephemeral=True)


@bot.tree.command(name="skip", description="⏭️ Passe à la musique suivante")
async def skip(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    state = guild_states[interaction.guild_id]
    if vc and (vc.is_playing() or vc.is_paused()):
        vc.stop()
        state.loop = False
        await interaction.response.send_message(embed=orion_embed("⏭️ Suivant", "Passage à la piste suivante."))
    else:
        await interaction.response.send_message("❌ Aucune musique en cours.", ephemeral=True)


@bot.tree.command(name="stop", description="⏹️ Arrête la musique et vide la file")
async def stop(interaction: discord.Interaction):
    vc = interaction.guild.voice_client
    if vc:
        state = guild_states[interaction.guild_id]
        state.queue.clear()
        state.current = None
        state.loop = False
        state.loop_queue = False
        state.is_radio = False
        vc.stop()
        await vc.disconnect()
        await interaction.response.send_message(embed=orion_embed("⏹️ Arrêt", "Musique arrêtée. À bientôt !"))
    else:
        await interaction.response.send_message("❌ Je ne suis dans aucun salon vocal.", ephemeral=True)


@bot.tree.command(name="queue", description="📋 Affiche la file d'attente")
async def queue(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]
    if not state.current and not state.queue:
        await interaction.response.send_message(embed=orion_embed("📋 File vide", "Aucune musique en attente."))
        return

    desc = ""
    if state.current:
        desc += f"**▶️ En cours :** {state.current['title']} `{fmt_duration(state.current['duration'])}`\n\n"

    if state.queue:
        desc += "**📋 File d'attente :**\n"
        for i, track in enumerate(list(state.queue)[:15], 1):
            desc += f"`{i}.` {track['title']} `{fmt_duration(track['duration'])}`\n"
        if len(state.queue) > 15:
            desc += f"\n_...et {len(state.queue) - 15} autres pistes_"

    loops = []
    if state.loop:
        loops.append("🔂 Répétition")
    if state.loop_queue:
        loops.append("🔁 Répétition file")
    if state.autoplay:
        loops.append("🎲 Autoplay")
    if loops:
        desc += f"\n{' | '.join(loops)}"

    embed = orion_embed("📋 File d'attente", desc)
    embed.add_field(name="Total", value=f"{len(state.queue)} piste(s)", inline=True)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="nowplaying", description="🎵 Affiche la musique actuelle")
async def nowplaying(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]
    if not state.current:
        await interaction.response.send_message(embed=orion_embed("🎵 Rien en cours", "Aucune musique ne joue."))
        return

    track = state.current
    embed = orion_embed(
        "🎵 En cours de lecture",
        f"**{track['title']}**\n👤 {track['uploader']}\n⏱️ `{fmt_duration(track['duration'])}`",
        color=0xF39C12,
    )
    embed.set_thumbnail(url=track["thumbnail"])
    if track["webpage_url"]:
        embed.add_field(name="🔗 Lien", value=f"[YouTube]({track['webpage_url']})", inline=False)

    effects_on = [k for k, v in state.effects.items() if v and v is not False and v != 1.0]
    if effects_on:
        embed.add_field(name="🎛️ Effets actifs", value=", ".join(effects_on), inline=False)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="volume", description="🔊 Change le volume (0-100)")
@app_commands.describe(level="Volume entre 0 et 100")
async def volume(interaction: discord.Interaction, level: int):
    if not 0 <= level <= 100:
        await interaction.response.send_message("❌ Le volume doit être entre 0 et 100.", ephemeral=True)
        return
    state = guild_states[interaction.guild_id]
    state.volume = level / 100
    vc = interaction.guild.voice_client
    if vc and vc.source:
        vc.source.volume = state.volume
    bar = "█" * (level // 10) + "░" * (10 - level // 10)
    await interaction.response.send_message(
        embed=orion_embed("🔊 Volume", f"`{bar}` **{level}%**")
    )

# ─────────────────────────────────────────────
#  📻 RADIO
# ─────────────────────────────────────────────
@bot.tree.command(name="radio", description="📻 Lance une radio (nrj, funradio, skyrock, nostalgie)")
@app_commands.describe(station="Nom de la station")
@app_commands.choices(station=[
    app_commands.Choice(name="NRJ 🔥", value="nrj"),
    app_commands.Choice(name="Fun Radio 🎉", value="funradio"),
    app_commands.Choice(name="Skyrock 🌟", value="skyrock"),
    app_commands.Choice(name="Nostalgie 🎸", value="nostalgie"),
])
async def radio(interaction: discord.Interaction, station: str):
    await interaction.response.defer()
    vc = await ensure_voice(interaction)
    if not vc:
        return

    info = RADIO_STATIONS.get(station)
    if not info:
        await interaction.followup.send("❌ Station inconnue.", ephemeral=True)
        return

    state = guild_states[interaction.guild_id]
    state.queue.clear()
    state.is_radio = True

    if vc.is_playing() or vc.is_paused():
        vc.stop()
        await asyncio.sleep(0.5)

    source = discord.FFmpegPCMAudio(info["url"], **FFMPEG_OPTS)
    source = discord.PCMVolumeTransformer(source, volume=state.volume)
    vc.play(source)
    state.current = {"title": f"{info['emoji']} {info['name']} (Radio)", "duration": 0, "thumbnail": "", "webpage_url": ""}

    embed = orion_embed(
        f"{info['emoji']} Radio {info['name']}",
        "📡 Diffusion en direct !",
        color=0xE74C3C,
    )
    await interaction.followup.send(embed=embed)

# ─────────────────────────────────────────────
#  🎶 PLAYLISTS
# ─────────────────────────────────────────────
@bot.tree.command(name="playlist", description="🎶 Gestion des playlists (create / add / remove / play)")
@app_commands.describe(
    action="Action : create, add, remove, play",
    name="Nom de la playlist",
    song="Titre de la chanson (pour add/remove)",
)
@app_commands.choices(action=[
    app_commands.Choice(name="create – Créer une playlist", value="create"),
    app_commands.Choice(name="add – Ajouter une chanson", value="add"),
    app_commands.Choice(name="remove – Retirer une chanson", value="remove"),
    app_commands.Choice(name="play – Jouer la playlist", value="play"),
])
async def playlist(interaction: discord.Interaction, action: str, name: str, song: str = ""):
    guild_id = str(interaction.guild_id)
    if guild_id not in playlists_db:
        playlists_db[guild_id] = {}

    playlists = playlists_db[guild_id]

    if action == "create":
        if name in playlists:
            await interaction.response.send_message(f"❌ La playlist **{name}** existe déjà.", ephemeral=True)
        else:
            playlists[name] = []
            save_json(PLAYLISTS_FILE, playlists_db)
            await interaction.response.send_message(embed=orion_embed("🎶 Playlist créée", f"**{name}** est prête !"))

    elif action == "add":
        if name not in playlists:
            await interaction.response.send_message("❌ Playlist introuvable.", ephemeral=True)
        elif not song:
            await interaction.response.send_message("❌ Précise le titre de la chanson.", ephemeral=True)
        else:
            playlists[name].append(song)
            save_json(PLAYLISTS_FILE, playlists_db)
            await interaction.response.send_message(
                embed=orion_embed("➕ Ajouté", f"**{song}** ajouté à **{name}**.")
            )

    elif action == "remove":
        if name not in playlists:
            await interaction.response.send_message("❌ Playlist introuvable.", ephemeral=True)
        elif song not in playlists[name]:
            await interaction.response.send_message("❌ Chanson introuvable dans la playlist.", ephemeral=True)
        else:
            playlists[name].remove(song)
            save_json(PLAYLISTS_FILE, playlists_db)
            await interaction.response.send_message(
                embed=orion_embed("🗑️ Retiré", f"**{song}** retiré de **{name}**.")
            )

    elif action == "play":
        if name not in playlists or not playlists[name]:
            await interaction.response.send_message("❌ Playlist vide ou introuvable.", ephemeral=True)
            return

        await interaction.response.defer()
        vc = await ensure_voice(interaction)
        if not vc:
            return

        state = guild_states[interaction.guild_id]
        songs = playlists[name]
        added = 0
        for s in songs:
            track = await fetch_track(s)
            if track:
                state.queue.append(track)
                added += 1

        if not vc.is_playing():
            await play_next(interaction.guild_id, vc)

        await interaction.followup.send(
            embed=orion_embed("▶️ Playlist lancée", f"**{name}** : {added}/{len(songs)} pistes ajoutées.")
        )

# ─────────────────────────────────────────────
#  🎧 EFFETS AUDIO
# ─────────────────────────────────────────────
def toggle_effect(state: GuildState, effect: str) -> bool:
    state.effects[effect] = not state.effects[effect]
    return state.effects[effect]

async def apply_effects_and_restart(interaction: discord.Interaction, state: GuildState):
    """Redémarre la piste en cours avec les nouveaux effets."""
    vc = interaction.guild.voice_client
    if vc and state.current and not state.is_radio:
        current = state.current
        state.queue.appendleft(current)
        state.current = None
        vc.stop()
        await asyncio.sleep(0.3)


@bot.tree.command(name="bassboost", description="🎸 Active/désactive le bass boost")
async def bassboost(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]
    on = toggle_effect(state, "bassboost")
    await interaction.response.send_message(
        embed=orion_embed("🎸 Bass Boost", f"{'✅ Activé' if on else '❌ Désactivé'}")
    )
    await apply_effects_and_restart(interaction, state)


@bot.tree.command(name="nightcore", description="🌙 Active/désactive le mode Nightcore")
async def nightcore(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]
    on = toggle_effect(state, "nightcore")
    await interaction.response.send_message(
        embed=orion_embed("🌙 Nightcore", f"{'✅ Activé' if on else '❌ Désactivé'}")
    )
    await apply_effects_and_restart(interaction, state)


@bot.tree.command(name="echo", description="🔁 Active/désactive l'écho")
async def echo(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]
    on = toggle_effect(state, "echo")
    await interaction.response.send_message(
        embed=orion_embed("🔁 Écho", f"{'✅ Activé' if on else '❌ Désactivé'}")
    )
    await apply_effects_and_restart(interaction, state)


@bot.tree.command(name="karaoke", description="🎤 Active/désactive le mode Karaoké (retire les voix)")
async def karaoke(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]
    on = toggle_effect(state, "karaoke")
    await interaction.response.send_message(
        embed=orion_embed("🎤 Karaoké", f"{'✅ Activé – voix retirées' if on else '❌ Désactivé'}")
    )
    await apply_effects_and_restart(interaction, state)


@bot.tree.command(name="speed", description="⚡ Change la vitesse de lecture (0.5 à 2.0)")
@app_commands.describe(value="Vitesse : 0.5 (lent) → 1.0 (normal) → 2.0 (rapide)")
async def speed(interaction: discord.Interaction, value: float):
    if not 0.5 <= value <= 2.0:
        await interaction.response.send_message("❌ La vitesse doit être entre 0.5 et 2.0.", ephemeral=True)
        return
    state = guild_states[interaction.guild_id]
    state.effects["speed"] = value
    await interaction.response.send_message(
        embed=orion_embed("⚡ Vitesse", f"Vitesse réglée à **{value}x**")
    )
    await apply_effects_and_restart(interaction, state)


@bot.tree.command(name="reverb", description="🌊 Active/désactive la réverbération")
async def reverb(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]
    on = toggle_effect(state, "reverb")
    await interaction.response.send_message(
        embed=orion_embed("🌊 Réverb", f"{'✅ Activé' if on else '❌ Désactivé'}")
    )
    await apply_effects_and_restart(interaction, state)

# ─────────────────────────────────────────────
#  ⭐ SYSTÈME AVANCÉ
# ─────────────────────────────────────────────
@bot.tree.command(name="favorites", description="⭐ Gérer vos musiques préférées (add / list / play)")
@app_commands.describe(action="add / list / play", song="Titre (pour add)")
@app_commands.choices(action=[
    app_commands.Choice(name="add – Ajouter la musique actuelle", value="add"),
    app_commands.Choice(name="list – Voir vos favoris", value="list"),
    app_commands.Choice(name="play – Jouer vos favoris", value="play"),
])
async def favorites(interaction: discord.Interaction, action: str, song: str = ""):
    user_id = str(interaction.user.id)
    if user_id not in favorites_db:
        favorites_db[user_id] = []

    favs = favorites_db[user_id]

    if action == "add":
        state = guild_states[interaction.guild_id]
        track_title = song or (state.current["title"] if state.current else None)
        if not track_title:
            await interaction.response.send_message("❌ Aucune musique en cours.", ephemeral=True)
            return
        if track_title in favs:
            await interaction.response.send_message("⚠️ Déjà dans tes favoris.", ephemeral=True)
            return
        favs.append(track_title)
        save_json(FAVORITES_FILE, favorites_db)
        await interaction.response.send_message(
            embed=orion_embed("⭐ Favori ajouté", f"**{track_title}** ajouté à tes favoris !")
        )

    elif action == "list":
        if not favs:
            await interaction.response.send_message(embed=orion_embed("⭐ Favoris vides", "Aucun favori pour l'instant."))
            return
        desc = "\n".join(f"`{i}.` {s}" for i, s in enumerate(favs[:20], 1))
        await interaction.response.send_message(embed=orion_embed(f"⭐ Favoris de {interaction.user.display_name}", desc))

    elif action == "play":
        if not favs:
            await interaction.response.send_message("❌ Aucun favori.", ephemeral=True)
            return
        await interaction.response.defer()
        vc = await ensure_voice(interaction)
        if not vc:
            return
        state = guild_states[interaction.guild_id]
        added = 0
        for s in favs:
            track = await fetch_track(s)
            if track:
                state.queue.append(track)
                added += 1
        if not vc.is_playing():
            await play_next(interaction.guild_id, vc)
        await interaction.followup.send(
            embed=orion_embed("▶️ Favoris lancés", f"{added} piste(s) ajoutées à la file.")
        )


@bot.tree.command(name="lyrics", description="📝 Affiche les paroles de la musique actuelle")
@app_commands.describe(song="Titre de la chanson (facultatif)")
async def lyrics(interaction: discord.Interaction, song: str = ""):
    await interaction.response.defer()
    state = guild_states[interaction.guild_id]
    title = song or (state.current["title"] if state.current else None)
    if not title:
        await interaction.followup.send("❌ Aucune musique en cours.", ephemeral=True)
        return

    # Intégration Genius via API ou scraping – ici on simule avec un message d'info
    embed = orion_embed(
        f"📝 Paroles : {title}",
        "🔗 Les paroles sont disponibles sur [Genius](https://genius.com/search?q=" + title.replace(" ", "+") + ")\n\n"
        "_Pour des paroles automatiques, configure une clé API Genius dans `config.py`._",
        color=0xFFD700,
    )
    await interaction.followup.send(embed=embed)


@bot.tree.command(name="autoplay", description="🎲 Active/désactive la lecture automatique")
async def autoplay(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]
    state.autoplay = not state.autoplay
    await interaction.response.send_message(
        embed=orion_embed("🎲 Autoplay", f"{'✅ Activé' if state.autoplay else '❌ Désactivé'}")
    )


@bot.tree.command(name="loop", description="🔂 Répète la musique actuelle")
async def loop(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]
    state.loop = not state.loop
    if state.loop:
        state.loop_queue = False
    await interaction.response.send_message(
        embed=orion_embed("🔂 Répétition", f"{'✅ Activée – piste actuelle' if state.loop else '❌ Désactivée'}")
    )


@bot.tree.command(name="loopqueue", description="🔁 Répète toute la file d'attente")
async def loopqueue(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]
    state.loop_queue = not state.loop_queue
    if state.loop_queue:
        state.loop = False
    await interaction.response.send_message(
        embed=orion_embed("🔁 Répétition file", f"{'✅ Activée – toute la file' if state.loop_queue else '❌ Désactivée'}")
    )

# ─────────────────────────────────────────────
#  🏆 FUN
# ─────────────────────────────────────────────
@bot.tree.command(name="topmusic", description="🏆 Musiques les plus jouées sur ce serveur")
async def topmusic(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]
    if not state.play_counts:
        await interaction.response.send_message(embed=orion_embed("🏆 Top Musiques", "Aucune statistique disponible."))
        return
    sorted_songs = sorted(state.play_counts.items(), key=lambda x: x[1], reverse=True)[:10]
    desc = "\n".join(f"`{i}.` **{t}** — {c} écoute(s)" for i, (t, c) in enumerate(sorted_songs, 1))
    await interaction.response.send_message(embed=orion_embed("🏆 Top Musiques", desc))


@bot.tree.command(name="stats", description="📊 Statistiques d'écoute du serveur")
async def stats(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]
    embed = orion_embed("📊 Statistiques d'écoute", color=0x9B59B6)
    embed.add_field(name="🎵 Pistes jouées", value=str(state.songs_played), inline=True)
    embed.add_field(name="⏱️ Temps total", value=fmt_duration(state.total_duration), inline=True)
    embed.add_field(name="📋 File actuelle", value=str(len(state.queue)), inline=True)
    embed.add_field(name="🎸 Artistes uniques", value=str(len(set(state.play_counts.keys()))), inline=True)
    if state.play_counts:
        top = max(state.play_counts, key=state.play_counts.get)
        embed.add_field(name="👑 Chanson la + jouée", value=top, inline=False)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="guesssong", description="🎮 Lance un quiz : devine la chanson !")
async def guesssong(interaction: discord.Interaction):
    state = guild_states[interaction.guild_id]

    if not state.play_history:
        await interaction.response.send_message("❌ Pas encore d'historique pour le quiz.", ephemeral=True)
        return

    answer = random.choice(state.play_history)
    hints_pool = [answer["title"][:3] + "…", f"{len(answer['title'])} lettres", f"👤 {answer['uploader']}"]
    hint = random.choice(hints_pool)

    embed = orion_embed(
        "🎮 Devine la chanson !",
        f"🎵 Quelle est cette chanson ?\n\n**Indice :** _{hint}_\n\n_Tu as 30 secondes !_",
        color=0xE67E22,
    )
    await interaction.response.send_message(embed=embed)

    def check(m):
        return (
            m.channel == interaction.channel
            and m.author != bot.user
            and answer["title"].lower() in m.content.lower()
        )

    try:
        msg = await bot.wait_for("message", check=check, timeout=30.0)
        win_embed = orion_embed(
            "🎉 Bravo !",
            f"**{msg.author.mention}** a trouvé !\nLa réponse était : **{answer['title']}**",
            color=0x2ECC71,
        )
        await interaction.channel.send(embed=win_embed)
    except asyncio.TimeoutError:
        lose_embed = orion_embed(
            "⏱️ Temps écoulé !",
            f"La réponse était : **{answer['title']}**",
            color=0xE74C3C,
        )
        await interaction.channel.send(embed=lose_embed)

# ─────────────────────────────────────────────
#  Lancement
# ─────────────────────────────────────────────
if __name__ == "__main__":
    bot.run(TOKEN)
