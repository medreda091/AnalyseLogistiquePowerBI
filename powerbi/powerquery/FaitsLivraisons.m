// Table de faits : une ligne par livraison (16 783 livraisons).
// La requête écarte toute ligne incohérente : retard différent de
// délai réel moins délai promis, indicateur à temps incohérent
// avec le retard, ou montant non positif (aucune sur ces données).
// Coller dans une requête vide nommée "FaitsLivraisons".
let
    Source = Csv.Document(
        File.Contents(DossierDonnees & "\FaitsLivraisons.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.None]
    ),
    EnTetes = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Types = Table.TransformColumnTypes(EnTetes, {
        {"LivraisonId", Int64.Type},
        {"MoisId", Int64.Type},
        {"DateExpedition", type date},
        {"DateLivraisonPromise", type date},
        {"DateLivraisonReelle", type date},
        {"TransporteurId", Int64.Type},
        {"ZoneId", Int64.Type},
        {"TypeEnvoiId", Int64.Type},
        {"DelaiPromisJours", Int64.Type},
        {"DelaiReelJours", Int64.Type},
        {"RetardJours", Int64.Type},
        {"ATemps", Int64.Type},
        {"Incident", Int64.Type},
        {"Conforme", Int64.Type},
        {"NbColis", Int64.Type},
        {"PoidsKg", type number},
        {"CoutTransport", Currency.Type},
        {"ValeurMarchandise", Currency.Type}
    }),
    SansClesNulles = Table.SelectRows(Types, each [LivraisonId] <> null),
    SansDoublons = Table.Distinct(SansClesNulles, {"LivraisonId"}),
    Coherentes = Table.SelectRows(SansDoublons, each
        [RetardJours] = [DelaiReelJours] - [DelaiPromisJours]
        and (([RetardJours] <= 0 and [ATemps] = 1)
             or ([RetardJours] > 0 and [ATemps] = 0))
        and [NbColis] >= 1 and [PoidsKg] > 0
        and [CoutTransport] > 0 and [ValeurMarchandise] > 0)
in
    Coherentes
