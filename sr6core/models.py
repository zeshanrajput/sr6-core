"""
Backward-compatible Pydantic schema re-export shim.

All canonical StatBlock and Creation models live in `sr6core.character.model`.
"""

from sr6core.character.model import (
    AIStatBlock,
    AdeptPowerStatBlock,
    ArmorStatBlock,
    AttributeBlock,
    CharacterSchema as Character,
    ComplexForm,
    ComplexFormStatBlock,
    Contact,
    CreationBudget,
    CyberwareStatBlock,
    Drone,
    LivingPersona,
    LivingPersonaASDF,
    MetaEcho,
    NPCStatBlock,
    NPCWeaponEntry,
    Quality,
    QualityStatBlock,
    Skill,
    SpellStatBlock,
    SpiritStatBlock,
    SpriteStatBlock,
    VehicleStatBlock,
    WeaponStatBlock,
)

__all__ = [
    "AttributeBlock",
    "LivingPersonaASDF",
    "LivingPersona",
    "Skill",
    "Quality",
    "ComplexForm",
    "MetaEcho",
    "Contact",
    "Drone",
    "CreationBudget",
    "Character",
    "WeaponStatBlock",
    "ArmorStatBlock",
    "VehicleStatBlock",
    "SpellStatBlock",
    "AdeptPowerStatBlock",
    "QualityStatBlock",
    "CyberwareStatBlock",
    "NPCWeaponEntry",
    "NPCStatBlock",
    "ComplexFormStatBlock",
    "SpriteStatBlock",
    "SpiritStatBlock",
    "AIStatBlock",
]
