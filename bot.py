import discord
from discord import app_commands
from discord.ext import tasks
import json
import asyncio
from datetime import datetime, timedelta, timezone
import os

TOKEN = os.getenv("TOKEN")
GUILD_ID = 1505984772508356730
ROLE_LSPD = 1508545461710098443
ABSENCE_CHANNEL_ID = 1508545643151491285
ABSENT_ROLE_ID = 1515134783020208278

ROLES_COMMANDEMENT = {
    1515862770590027856,
    1515840724036489310,
    1508545408539033682,
    1508545406731161701
}

dernier_dispatch = None

# ==========================================
# FONCTIONS REUTILISABLES (JSON)
# ==========================================
def est_commandement(member):
    return any(role.id in ROLES_COMMANDEMENT for role in member.roles)

def charger_absences():
    try:
        with open("absences.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return []

def sauvegarder_absences(data):
    with open("absences.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

def charger_templates():
    try:
        with open("templates.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}

def sauvegarder_templates(data):
    with open("templates.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


# ==========================================
# MODALS (SORTIS DES COMMANDES)
# ==========================================
class AbsenceDispatchModal(discord.ui.Modal, title="Déclaration d'absence"):
    matricule = discord.ui.TextInput(label="Matricule")
    prenom = discord.ui.TextInput(label="Prénom")
    nom = discord.ui.TextInput(label="Nom")
    motif = discord.ui.TextInput(label="Motif", style=discord.TextStyle.paragraph)

    def __init__(self, dispatch_view):
        super().__init__()
        self.dispatch_view = dispatch_view

    async def on_submit(self, interaction: discord.Interaction):
        uid = interaction.user.id
        self.dispatch_view.presents.discard(uid)
        self.dispatch_view.retards.discard(uid)
        self.dispatch_view.absents.add(uid)
        self.dispatch_view.update_labels()

        role_absent = interaction.guild.get_role(ABSENT_ROLE_ID)
        if role_absent:
            try:
                await interaction.user.add_roles(role_absent)
            except:
                pass

        data = charger_absences()
        data.append({
            "user_id": interaction.user.id,
            "fin": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
        })
        sauvegarder_absences(data)

        salon = interaction.guild.get_channel(ABSENCE_CHANNEL_ID)
        if salon:
            embed = discord.Embed(title="📅 Absence signalée via Dispatch", color=discord.Color.orange())
            embed.add_field(name="Matricule", value=self.matricule.value, inline=True)
            embed.add_field(name="Prénom", value=self.prenom.value, inline=True)
            embed.add_field(name="Nom", value=self.nom.value, inline=True)
            embed.add_field(name="Motif", value=self.motif.value, inline=False)
            embed.set_footer(text=interaction.user.display_name)
            await salon.send(embed=embed)

        await interaction.response.edit_message(view=self.dispatch_view)
        await interaction.followup.send("✅ Absence enregistrée pour 24h.", ephemeral=True)


class DispatchModal(discord.ui.Modal, title="Créer un Dispatch"):
    titre = discord.ui.TextInput(label="Titre")
    description = discord.ui.TextInput(label="Description", style=discord.TextStyle.paragraph)

    async def on_submit(self, interaction: discord.Interaction):
        global dernier_dispatch
        embed = discord.Embed(title=f"🚔 {self.titre.value}", description=self.description.value, color=discord.Color.blue())
        embed.timestamp = discord.utils.utcnow()

        vue = DispatchView()
        dernier_dispatch = vue

        await interaction.response.send_message(content=f"<@&{ROLE_LSPD}>", embed=embed, view=vue)


class TemplateModal(discord.ui.Modal, title="Template"):
    contenu = discord.ui.TextInput(label="Message de la template", style=discord.TextStyle.paragraph, max_length=4000)

    async def on_submit(self, interaction: discord.Interaction):
        templates = charger_templates()
        salon_id = str(interaction.channel.id)

        message = await interaction.channel.send(self.contenu.value)
        templates[salon_id] = {
            "contenu": self.contenu.value,
            "message_id": message.id
        }
        sauvegarder_templates(templates)
        await interaction.response.send_message("✅ Template enregistrée.", ephemeral=True)


class AbsentModal(discord.ui.Modal, title="Déclaration d'absence"):
    matricule = discord.ui.TextInput(label="Matricule")
    prenom = discord.ui.TextInput(label="Prénom")
    nom = discord.ui.TextInput(label="Nom")
    motif = discord.ui.TextInput(label="Motif", style=discord.TextStyle.paragraph)
    duree = discord.ui.TextInput(label="Durée (heures)")

    async def on_submit(self, interaction: discord.Interaction):
        try:
            heures = int(self.duree.value)
        except:
            await interaction.response.send_message("❌ Durée invalide.", ephemeral=True)
            return

        role_absent = interaction.guild.get_role(ABSENT_ROLE_ID)
        if role_absent:
            try:
                await interaction.user.add_roles(role_absent)
            except:
                pass

        data = charger_absences()
        data.append({
            "user_id": interaction.user.id,
            "fin": (datetime.now(timezone.utc) + timedelta(hours=heures)).isoformat()
        })
        sauvegarder_absences(data)

        salon = interaction.guild.get_channel(ABSENCE_CHANNEL_ID)
        if salon:
            embed = discord.Embed(title="📅 Nouvelle absence", color=discord.Color.orange())
            embed.add_field(name="Matricule", value=self.matricule.value, inline=True)
            embed.add_field(name="Prénom", value=self.prenom.value, inline=True)
            embed.add_field(name="Nom", value=self.nom.value, inline=True)
            embed.add_field(name="Motif", value=self.motif.value, inline=False)
            embed.add_field(name="Durée", value=f"{heures} heure(s)", inline=True)
            await salon.send(embed=embed)

        await interaction.response.send_message("✅ Absence enregistrée.", ephemeral=True)


# ==========================================
# VIEWS (BOUTONS)
# ==========================================
class DispatchView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.presents = set()
        self.retards = set()
        self.absents = set()

    def update_labels(self):
        self.present.label = f"🟢 Présent ({len(self.presents)})"
        self.retard.label = f"🟡 Retard ({len(self.retards)})"
        self.absent.label = f"🔴 Absent ({len(self.absents)})"

    @discord.ui.button(label="🟢 Présent (0)", style=discord.ButtonStyle.success)
    async def present(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        self.retards.discard(uid)
        self.absents.discard(uid)
        self.presents.add(uid)
        self.update_labels()
        await interaction.response.edit_message(view=self)

    @discord.ui.button(label="🟡 Retard (0)", style=discord.ButtonStyle.secondary)
    async def retard(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        self.presents.discard(uid)
        self.absents.discard(uid)
        self.retards.add(uid)
        self.update_labels()
        await interaction.response.edit_message(view=self)

    @discord.ui.button(label="🔴 Absent (0)", style=discord.ButtonStyle.danger)
    async def absent(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AbsenceDispatchModal(self))

    @discord.ui.button(label="📋 Voir les votes", style=discord.ButtonStyle.primary, row=1)
    async def votes(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        presents = [guild.get_member(x).display_name for x in self.presents if guild.get_member(x)]
        retards = [guild.get_member(x).display_name for x in self.retards if guild.get_member(x)]
        absents = [guild.get_member(x).display_name for x in self.absents if guild.get_member(x)]

        texte = (
            f"🟢 **Présents** :\n{chr(10).join(presents) or 'Aucun'}\n\n"
            f"🟡 **Retards** :\n{chr(10).join(retards) or 'Aucun'}\n\n"
            f"🔴 **Absents** :\n{chr(10).join(absents) or 'Aucun'}"
        )
        await interaction.response.send_message(texte, ephemeral=True)


# ==========================================
# CLIENT & COMMANDES TREE
# ==========================================
class Client(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        verifier_absences.start(self)
        guild = discord.Object(id=GUILD_ID)
        
        # Force l'arborescence à copier les commandes globales vers le serveur cible
        self.tree.copy_global_to(guild=guild)
        synced = await self.tree.sync(guild=guild)

        print("\n===== COMMANDES SYNC =====")
        for cmd in synced:
            print(cmd.name)
        print("==========================\n")

client = Client()

@client.event
async def on_ready():
    print(f"✅ Connecté en tant que {client.user}")

@tasks.loop(minutes=1)
async def verifier_absences(bot_client):
    guild = bot_client.get_guild(GUILD_ID)
    if not guild:
        return

    data = charger_absences()
    nouveau = []
    role_absent = guild.get_role(ABSENT_ROLE_ID)
    maintenant = datetime.now(timezone.utc)

    for absence in data:
        fin = datetime.fromisoformat(absence["fin"])
        membre = guild.get_member(int(absence["user_id"]))

        if fin <= maintenant:
            if membre and role_absent and role_absent in membre.roles:
                try:
                    await membre.remove_roles(role_absent, reason="Fin absence automatique")
                except:
                    pass
        else:
            nouveau.append(absence)

    sauvegarder_absences(nouveau)

# COMMANDES SLASH
@client.tree.command(name="dispatch", description="Créer un dispatch")
async def dispatch(interaction: discord.Interaction):
    if not est_commandement(interaction.user):
        await interaction.response.send_message("❌ Permission refusée.", ephemeral=True)
        return
    await interaction.response.send_modal(DispatchModal())

@client.tree.command(name="rappel", description="Rappeler les membres n'ayant pas répondu")
async def rappel(interaction: discord.Interaction):
    global dernier_dispatch
    if not est_commandement(interaction.user):
        await interaction.response.send_message("❌ Permission refusée.", ephemeral=True)
        return
    if dernier_dispatch is None:
        await interaction.response.send_message("❌ Aucun dispatch actif.", ephemeral=True)
        return

    role = interaction.guild.get_role(ROLE_LSPD)
    if not role:
        await interaction.response.send_message("❌ Le rôle LSPD spécifié est introuvable.", ephemeral=True)
        return

    votes = dernier_dispatch.presents | dernier_dispatch.retards | dernier_dispatch.absents
    non_repondus = [membre.mention for membre in role.members if not membre.bot and membre.id not in votes]

    if not non_repondus:
        await interaction.response.send_message("✅ Tout le monde a répondu.")
        return
    await interaction.response.send_message("📢 **Rappel Dispatch**\n\n" + "\n".join(non_repondus))

@client.tree.command(name="template", description="Créer ou modifier la template du salon")
async def template(interaction: discord.Interaction):
    if not est_commandement(interaction.user):
        await interaction.response.send_message("❌ Permission refusée.", ephemeral=True)
        return
    await interaction.response.send_modal(TemplateModal())

@client.tree.command(name="supprimertemplate", description="Supprimer la template du salon")
async def supprimertemplate(interaction: discord.Interaction):
    if not est_commandement(interaction.user):
        await interaction.response.send_message("❌ Permission refusée.", ephemeral=True)
        return

    templates = charger_templates()
    salon_id = str(interaction.channel.id)
    if salon_id not in templates:
        await interaction.response.send_message("❌ Aucune template trouvée.", ephemeral=True)
        return

    del templates[salon_id]
    sauvegarder_templates(templates)
    await interaction.response.send_message("✅ Template supprimée.", ephemeral=True)

@client.tree.command(name="absent", description="Déclarer une absence")
async def absent(interaction: discord.Interaction):
    await interaction.response.send_modal(AbsentModal())

@client.event
async def on_message(message):
    if message.author.bot:
        return

    templates = charger_templates()
    salon_id = str(message.channel.id)
    if salon_id not in templates:
        return

    template = templates[salon_id]
    try:
        ancien = await message.channel.fetch_message(template["message_id"])
        await ancien.delete()
    except:
        pass

    nouveau = await message.channel.send(template["contenu"])
    template["message_id"] = nouveau.id
    templates[salon_id] = template
    sauvegarder_templates(templates)

client.run(TOKEN)
