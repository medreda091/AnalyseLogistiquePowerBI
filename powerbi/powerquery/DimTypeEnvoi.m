// Dimension type d'envoi : 4 types, avec leur délai promis de base
// (avant le jour supplémentaire des zones intermédiaires et éloignées).
// Coller dans une requête vide nommée "DimTypeEnvoi".
let
    Source = Csv.Document(
        File.Contents(DossierDonnees & "\DimTypeEnvoi.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.None]
    ),
    EnTetes = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Types = Table.TransformColumnTypes(EnTetes, {
        {"TypeEnvoiId", Int64.Type},
        {"TypeEnvoi", type text},
        {"DelaiPromisBaseJours", Int64.Type}
    }),
    SansClesNulles = Table.SelectRows(Types, each [TypeEnvoiId] <> null),
    SansDoublons = Table.Distinct(SansClesNulles, {"TypeEnvoiId"})
in
    SansDoublons
