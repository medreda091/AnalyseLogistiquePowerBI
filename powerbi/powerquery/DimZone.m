// Dimension zone : 7 zones de livraison et leur éloignement.
// Coller dans une requête vide nommée "DimZone".
let
    Source = Csv.Document(
        File.Contents(DossierDonnees & "\DimZone.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.None]
    ),
    EnTetes = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Types = Table.TransformColumnTypes(EnTetes, {
        {"ZoneId", Int64.Type},
        {"Zone", type text},
        {"Eloignement", type text}
    }),
    SansClesNulles = Table.SelectRows(Types, each [ZoneId] <> null),
    SansDoublons = Table.Distinct(SansClesNulles, {"ZoneId"})
in
    SansDoublons
