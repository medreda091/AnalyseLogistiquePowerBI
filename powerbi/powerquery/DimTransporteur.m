// Dimension transporteur : 6 transporteurs et leur segment.
// Coller dans une requête vide nommée "DimTransporteur".
let
    Source = Csv.Document(
        File.Contents(DossierDonnees & "\DimTransporteur.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.None]
    ),
    EnTetes = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Types = Table.TransformColumnTypes(EnTetes, {
        {"TransporteurId", Int64.Type},
        {"Transporteur", type text},
        {"Segment", type text}
    }),
    SansClesNulles = Table.SelectRows(Types, each [TransporteurId] <> null),
    SansDoublons = Table.Distinct(SansClesNulles, {"TransporteurId"})
in
    SansDoublons
