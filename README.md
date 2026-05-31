# 🌌 Orion Music — Bot Discord

Bot Discord de musique complet avec lecture YouTube, radio, playlists, effets audio et plus.

---

## ⚡ Installation rapide

### 1. Prérequis

- Python 3.10+
- FFmpeg installé et dans le PATH

```bash
# Ubuntu / Debian
sudo apt install ffmpeg

# Windows → https://ffmpeg.org/download.html
# macOS
brew install ffmpeg
```

### 2. Installer les dépendances

```bash
pip install -r requirements.txt
```

### 3. Configurer le token

Remplace `VOTRE_TOKEN_ICI` dans `bot.py` ligne 14, ou utilise une variable d'environnement :

```bash
# Linux / macOS
export DISCORD_TOKEN="ton_token_ici"

# Windows (PowerShell)
$env:DISCORD_TOKEN="ton_token_ici"
```

### 4. Lancer le bot

```bash
python bot.py
```

---

## 🔧 Créer l'application Discord

1. Va sur https://discord.com/developers/applications
2. **New Application** → Donne-lui le nom **Orion Music**
3. Onglet **Bot** → **Add Bot** → copie le token
4. Onglet **OAuth2 > URL Generator** :
   - Scopes : `bot`, `applications.commands`
   - Permissions : `Connect`, `Speak`, `Send Messages`, `Embed Links`, `Read Message History`
5. Copie l'URL et invite le bot sur ton serveur

---

## 📋 Commandes disponibles

### 🎵 Musique
| Commande | Description |
|---|---|
| `/play <titre>` | Lance une musique depuis YouTube |
| `/pause` | Met en pause |
| `/resume` | Reprend la lecture |
| `/skip` | Passe à la suivante |
| `/stop` | Arrête et déconnecte |
| `/queue` | Affiche la file d'attente |
| `/nowplaying` | Musique en cours |
| `/volume <0-100>` | Change le volume |

### 📻 Radio
| Commande | Description |
|---|---|
| `/radio nrj` | NRJ en direct |
| `/radio funradio` | Fun Radio en direct |
| `/radio skyrock` | Skyrock en direct |
| `/radio nostalgie` | Nostalgie en direct |

### 🎶 Playlists
| Commande | Description |
|---|---|
| `/playlist create <nom>` | Crée une playlist |
| `/playlist add <nom> <chanson>` | Ajoute une chanson |
| `/playlist remove <nom> <chanson>` | Retire une chanson |
| `/playlist play <nom>` | Joue une playlist |

### 🎧 Effets Audio
| Commande | Description |
|---|---|
| `/bassboost` | Bass boost (toggle) |
| `/nightcore` | Mode Nightcore (toggle) |
| `/echo` | Écho (toggle) |
| `/karaoke` | Retire les voix (toggle) |
| `/speed <0.5-2.0>` | Change la vitesse |
| `/reverb` | Réverbération (toggle) |

### ⭐ Avancé
| Commande | Description |
|---|---|
| `/favorites add` | Ajoute la musique actuelle aux favoris |
| `/favorites list` | Voir tes favoris |
| `/favorites play` | Jouer tes favoris |
| `/lyrics [chanson]` | Lien vers les paroles |
| `/autoplay` | Lecture auto après la file |
| `/loop` | Répète la piste actuelle |
| `/loopqueue` | Répète toute la file |

### 🏆 Fun
| Commande | Description |
|---|---|
| `/topmusic` | Top des musiques jouées |
| `/stats` | Statistiques d'écoute |
| `/guesssong` | Quiz : devine la chanson ! |

---

## 🗂️ Structure des fichiers

```
orion-music/
├── bot.py           ← Code principal du bot
├── requirements.txt ← Dépendances Python
├── README.md        ← Ce fichier
├── playlists.json   ← Playlists (généré auto)
└── favorites.json   ← Favoris (généré auto)
```

---

## 💡 Conseils

- **Paroles automatiques** : intègre l'API [Genius](https://genius.com/api-clients) pour des paroles inline
- **Hébergement** : Railway, Render, VPS Ubuntu ou Raspberry Pi
- **Logs** : active le module `logging` de Python pour debug

---

> Fait avec ❤️ pour Discord | Orion Music 🌌
