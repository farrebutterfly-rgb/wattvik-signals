# Uppgift: Aktivera PCN-flödet för sju tillverkare

**Utförs av:** kompisen (mänsklig registrering krävs)
**Tidsbudget:** ~30 minuter
**Deadline:** inom en vecka (så historiken börjar räknas tidigt)

## Varför

Tillverkarnas PCN/EOL-notiser distribueras enligt branschstandard (JEDEC JESD46)
via e-post till registrerade mottagare. De finns inte som öppna RSS-flöden.
Därför är följande källor för närvarande **parkerade** i KRETS:

- STMicroelectronics
- Infineon
- onsemi
- NXP
- Texas Instruments
- Renesas
- Vishay (redan aktiv via öppen webb, men kan också gå via inkorgen)

## Vad du ska göra

1. **Skapa ett dedikerat e-postkonto** på egen domän, t.ex. `signals@<din-domain>`.
   - Använd en domän du äger.
   - Vidarebefordra/bevara lösenordet säkert (aldrig i repot).

2. **Registrera kontot på varje tillverkares PCN-utskick.** Länkar (kontrollera 2026-08-21):
   - STMicroelectronics: https://www.st.com/content/st_com/en/search.html#q=pcn-tab (sök efter PCN subscription)
   - Infineon: https://www.infineon.com/cms/en/product/prompages/pcn-subscription/
   - onsemi: https://www.onsemi.com/support/pcn-notification
   - NXP: https://www.nxp.com/support/pcn-notification:PCN-NOTIFICATION
   - Texas Instruments: https://www.ti.com/quality/pcn.html
   - Renesas: https://www.renesas.com/en/about/quality-environment/product-change-notices
   - Vishay: https://www.vishay.com/en/contact/registration/

   > Om en länk ändrats: googla `"<tillverkare> PCN subscription email"`.

3. **Spara bevis i repot.** När du får bekräftelsemejlen:
   - Vidarebefordra eller spara som PDF/EML i `licenses/<tillverkare>_confirmation/`
   - Uppdatera `licenses/<tillverkare>.md` med:
     - aktiveringsdatum
     - inkorgsadress
     - att prenumerationen är bekräftad

4. **Meddela ägaren/agenten** när alla sju är klara.
   Då bygger agenten en inbox-parser som läser `signals@`-inkorgen och skriver
   PCN/EOL-rader till samma `public_signal`-tabell.

## Regler

- Agenten skickar inga mejl och gör inga registreringar.
- Registreringarna får endast göras av dig som äger domänen/företaget.
- Använd aldrig produktionscertifikat eller interna inloggningar.
