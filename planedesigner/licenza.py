"""Licenza, copyright e condizioni d'uso, nelle tre lingue.

Non passano da `tr`: al primo avvio si leggono prima di aver scelto la lingua. Se un testo cambia nella sostanza va aumentata `EDIZIONE`: così
il programma le mostra di nuovo a chi aveva accettato quelle di prima.
"""
from .lingua import _preferenze, _salva

COPYRIGHT = "© 2026 Mirko Malisan"
EDIZIONE = 1

# titolo, (intestazione, testo)...
CONDIZIONI = {
    "it": ("Condizioni d'uso", (
        ("Dati teorici e sperimentali", "I risultati di Plane Designer vengono da calcoli teorici e modelli sperimentali. Prestazioni, stabilità, resistenza della struttura, coppia dei servi, baricentro e comportamento "
         "nel simulatore sono stime: possono essere sbagliati e vanno verificati con altri mezzi prima di costruire e di volare."),
        ("Responsabilità di chi usa il programma", "Chi usa il programma è l'unico responsabile di come verifica i risultati, costruisce, collauda e fa volare il modello, della sicurezza di persone e cose e del rispetto delle "
         "regole di volo, di assicurazione e di registrazione del luogo in cui vola. I file esportati vanno controllati prima di tagliare, stampare o fresare."),
        ("Nessuna garanzia", "Il programma è fornito così com'è, senza garanzie di alcun tipo, nemmeno di idoneità a uno scopo particolare. Nei limiti consentiti dalla legge, l'autore non risponde di danni a "
         "persone o cose, perdite o costi che derivano dall'uso del programma, dei suoi risultati o dei file esportati."),
        ("Limiti di legge", "Queste condizioni non escludono né limitano le responsabilità che la legge applicabile non permette di escludere."),
        ("Licenza", "Plane Designer è software libero, {c}, con licenza GNU GPL versione 3. Puoi usarlo, studiarlo, modificarlo e ridistribuirlo alle condizioni della licenza, conservando l'indicazione "
         "dell'autore. Il testo completo è nel file LICENSE."))),
    "en": ("Terms of use", (
        ("Theoretical and experimental data", "Plane Designer's results come from theoretical calculations and experimental models. Performance, stability, structural strength, servo torque, centre of gravity and behaviour in the "
         "simulator are estimates: they may be wrong and must be checked by other means before you build and fly."),
        ("Responsibility of the user", "The user alone is responsible for checking the results, for building, testing and flying the model, for the safety of people and property, and for complying with the flight, insurance and "
         "registration rules that apply where they fly. Check exported files before cutting, printing or milling."),
        ("No warranty", "The program is provided as is, without warranty of any kind, including fitness for a particular purpose. To the extent permitted by law, the author is not liable for injury, damage, "
         "loss or costs arising from the use of the program, its results or the exported files."),
        ("Legal limits", "Nothing in these terms excludes or limits any liability that cannot be excluded or limited under applicable law."),
        ("Licence", "Plane Designer is free software, {c}, licensed under the GNU GPL version 3. You may use, study, modify and redistribute it under the terms of the licence, keeping the credit to the author. "
         "The full text is in the LICENSE file."))),
    "de": ("Nutzungsbedingungen", (
        ("Theoretische und experimentelle Daten", "Die Ergebnisse von Plane Designer beruhen auf theoretischen Berechnungen und experimentellen Modellen. Leistung, Stabilität, Festigkeit, Servo-Drehmoment, Schwerpunkt und "
         "Verhalten im Simulator sind Schätzungen: Sie können falsch sein und müssen vor dem Bauen und Fliegen auf anderem Weg geprüft werden."),
        ("Verantwortung der Nutzer", "Wer das Programm nutzt, ist allein dafür verantwortlich, die Ergebnisse zu prüfen, das Modell zu bauen, zu erproben und zu fliegen, für die Sicherheit von Personen und Sachen sowie für die "
         "Einhaltung der am Flugort geltenden Flug-, Versicherungs- und Registrierungsvorschriften. Exportierte Dateien sind vor dem Schneiden, Drucken oder Fräsen zu kontrollieren."),
        ("Keine Gewährleistung", "Das Programm wird ohne Mängelgewähr und ohne jede Garantie bereitgestellt, auch nicht für die Eignung zu einem bestimmten Zweck. Soweit gesetzlich zulässig, haftet der Autor nicht für "
         "Personen- oder Sachschäden, Verluste oder Kosten, die aus der Nutzung des Programms, seiner Ergebnisse oder der exportierten Dateien entstehen."),
        ("Gesetzliche Grenzen", "Diese Bedingungen schließen keine Haftung aus und beschränken keine Haftung, die nach geltendem Recht nicht ausgeschlossen oder beschränkt werden darf."),
        ("Lizenz", "Plane Designer ist freie Software, {c}, unter der GNU GPL Version 3. Du darfst sie nach den Bedingungen der Lizenz nutzen, untersuchen, ändern und weitergeben, wenn der Hinweis auf den Autor "
         "erhalten bleibt. Der vollständige Text steht in der Datei LICENSE."))),
}


def condizioni(lingua: str) -> str:
    """Le condizioni in HTML."""
    return "".join(f"<p><b>{t}</b><br>{x.format(c=COPYRIGHT)}</p>" for t, x in CONDIZIONI[lingua][1])


def accettate(dove=None) -> bool:
    return _preferenze(dove).get("condizioni") == EDIZIONE


def accetta(dove=None):
    _salva(dove, condizioni=EDIZIONE)
