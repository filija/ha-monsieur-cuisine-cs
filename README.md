# Monsieur Cuisine CS pro Home Assistant

Neoficiální integrace pro robota Monsieur Cuisine Smart (MC3.0) s češtinou, překladem receptů
a obrazovkou **Jídelníček**. Bez vazby na Lidl, SilverCrest nebo Tecpal.

## Co umí

- **Jídelníček** v postranním menu: vyber den a jídlo, dostaneš až 3 odzkoušené recepty z katalogu,
  jeden potvrdíš, nebo jídlo vynecháš. Německé recepty se přeloží a uloží jako vlastní.
- **Nástroje pro AI** (Assist, MCP): hledání, překlad, import z webu, vlastní recepty, jídelníček.
- **Senzory**: stav vaření, nákupní seznam a týdenní plán.

Robota neovládá, jen čte jeho stav a zapisuje recepty a plán do účtu.

## Instalace

Potřebuje Home Assistant 2026.10 nebo novější.

1. V Marketplace (dříve HACS) přidej `https://github.com/filija/ha-monsieur-cuisine-cs` jako vlastní
   repozitář typu **Integration**, stáhni a restartuj Home Assistant.
2. Nastavení → Zařízení a služby → Přidat integraci → *Monsieur Cuisine (unofficial)*.
3. Zvol `cs-CZ` a na počítači projdi přihlášení podle okna. Adresu
   `lidl-com.monsieur-cuisine.companion://…` nikomu neposílej.
4. Pro návrhy v Jídelníčku nastav nějakou **AI úlohu** (AI Task), limit aspoň 16 000 tokenů,
   a pod ⚙ vyplň údaje o rodině.

## Dobré vědět

- Používá nedokumentované rozhraní, které může kdykoli přestat fungovat.
- Přihlašovací token leží v `.storage` Home Assistantu, a tedy i v zálohách. Heslo integrace nevidí.
- Údaje o rodině se při návrzích posílají zvolené AI. Její kontrola je jen pomůcka, u alergií čti etiketu.
- Před vařením zkontroluj teploty a rychlosti, hlavně u převedených receptů.

## Původ

Vychází z [artpi/ha-monsieur-cuisine](https://github.com/artpi/ha-monsieur-cuisine), což je fork
[MrVain74/ha-monsieur-cuisine](https://github.com/MrVain74/ha-monsieur-cuisine). Zápis jídelníčku podle
[MarcelWepper/Monsieur-Cuisine-HA](https://github.com/MarcelWepper/Monsieur-Cuisine-HA).
Licence MIT, viz [LICENSE](LICENSE). Změny v [CHANGELOG](CHANGELOG.md).
