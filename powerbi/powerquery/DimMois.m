// Dimension mois : une ligne par mois, de janvier 2024 à décembre 2025.
// Le mois de rattachement d'une livraison est celui de son expédition.
// Après chargement, marquer DimMois comme table de dates
// (Modélisation > Marquer comme table de dates, colonne DateDebut)
// pour que les mesures N-1 et cumul annuel fonctionnent.
// Coller dans une requête vide nommée "DimMois".
let
    Source = Csv.Document(
        File.Contents(DossierDonnees & "\DimMois.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.None]
    ),
    EnTetes = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Types = Table.TransformColumnTypes(EnTetes, {
        {"MoisId", Int64.Type},
        {"DateDebut", type date},
        {"Annee", Int64.Type},
        {"Trimestre", Int64.Type},
        {"Mois", Int64.Type},
        {"NomMois", type text},
        {"AnneeMois", type text}
    }),
    SansClesNulles = Table.SelectRows(Types, each [MoisId] <> null),
    SansDoublons = Table.Distinct(SansClesNulles, {"MoisId"})
in
    SansDoublons
