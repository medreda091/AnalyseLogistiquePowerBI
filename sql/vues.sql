-- Vues KPI du modèle logistique de Valoria.
-- Mêmes définitions que les mesures DAX : tous les taux sont des
-- divisions de sommes sur le périmètre de la vue, jamais des
-- moyennes de taux mensuels.

-- Indicateurs par transporteur, toutes années confondues.
CREATE OR REPLACE VIEW vue_kpi_transporteur AS
SELECT
    t.transporteur,
    t.segment,
    COUNT(*)                                   AS livraisons,
    SUM(f.nb_colis)                            AS colis,
    AVG(f.a_temps)                             AS taux_a_temps,
    AVG(f.conforme)                            AS taux_otif,
    AVG(f.incident)                            AS taux_incident,
    AVG(f.retard_jours)                        AS retard_moyen_jours,
    percentile_cont(0.5) WITHIN GROUP
        (ORDER BY f.retard_jours)              AS retard_median_jours,
    AVG(f.retard_jours) FILTER
        (WHERE f.retard_jours > 0)             AS retard_moyen_retards,
    SUM(f.cout_transport)                      AS cout_total,
    SUM(f.cout_transport) / COUNT(*)           AS cout_par_livraison,
    SUM(f.cout_transport) / SUM(f.nb_colis)    AS cout_par_colis,
    SUM(f.cout_transport) / SUM(f.poids_kg)    AS cout_par_kg,
    SUM(f.cout_transport)
        / SUM(f.valeur_marchandise)            AS part_transport_valeur
FROM faits_livraisons f
JOIN dim_transporteur t ON t.transporteur_id = f.transporteur_id
GROUP BY t.transporteur, t.segment;

-- Indicateurs par transporteur et par année : c'est ici que la
-- dégradation d'ExpressRoute en 2025 se voit.
CREATE OR REPLACE VIEW vue_kpi_transporteur_annee AS
SELECT
    t.transporteur,
    m.annee,
    COUNT(*)                                   AS livraisons,
    AVG(f.a_temps)                             AS taux_a_temps,
    AVG(f.conforme)                            AS taux_otif,
    AVG(f.incident)                            AS taux_incident,
    AVG(f.retard_jours)                        AS retard_moyen_jours,
    SUM(f.cout_transport)                      AS cout_total,
    SUM(f.cout_transport) / COUNT(*)           AS cout_par_livraison
FROM faits_livraisons f
JOIN dim_transporteur t ON t.transporteur_id = f.transporteur_id
JOIN dim_mois m ON m.mois_id = f.mois_id
GROUP BY t.transporteur, m.annee;

-- Indicateurs par zone de livraison.
CREATE OR REPLACE VIEW vue_kpi_zone AS
SELECT
    z.zone,
    z.eloignement,
    COUNT(*)                                   AS livraisons,
    AVG(f.delai_promis_jours)                  AS delai_promis_moyen,
    AVG(f.delai_reel_jours)                    AS delai_reel_moyen,
    AVG(f.a_temps)                             AS taux_a_temps,
    AVG(f.conforme)                            AS taux_otif,
    AVG(f.incident)                            AS taux_incident,
    SUM(f.cout_transport) / COUNT(*)           AS cout_par_livraison
FROM faits_livraisons f
JOIN dim_zone z ON z.zone_id = f.zone_id
GROUP BY z.zone, z.eloignement;

-- Indicateurs par type d'envoi.
CREATE OR REPLACE VIEW vue_kpi_type_envoi AS
SELECT
    e.type_envoi,
    COUNT(*)                                   AS livraisons,
    SUM(f.nb_colis)                            AS colis,
    AVG(f.delai_promis_jours)                  AS delai_promis_moyen,
    AVG(f.delai_reel_jours)                    AS delai_reel_moyen,
    AVG(f.a_temps)                             AS taux_a_temps,
    AVG(f.conforme)                            AS taux_otif,
    AVG(f.incident)                            AS taux_incident,
    SUM(f.cout_transport)                      AS cout_total,
    SUM(f.cout_transport) / COUNT(*)           AS cout_par_livraison,
    SUM(f.valeur_marchandise) / COUNT(*)       AS valeur_moyenne
FROM faits_livraisons f
JOIN dim_type_envoi e ON e.type_envoi_id = f.type_envoi_id
GROUP BY e.type_envoi;

-- Indicateurs par année.
CREATE OR REPLACE VIEW vue_kpi_annee AS
SELECT
    m.annee,
    COUNT(*)                                   AS livraisons,
    SUM(f.nb_colis)                            AS colis,
    AVG(f.a_temps)                             AS taux_a_temps,
    AVG(f.conforme)                            AS taux_otif,
    AVG(f.incident)                            AS taux_incident,
    AVG(f.retard_jours)                        AS retard_moyen_jours,
    SUM(f.cout_transport)                      AS cout_total,
    SUM(f.cout_transport) / COUNT(*)           AS cout_par_livraison,
    SUM(f.valeur_marchandise)                  AS valeur_totale
FROM faits_livraisons f
JOIN dim_mois m ON m.mois_id = f.mois_id
GROUP BY m.annee;

-- Suivi mensuel par transporteur : volume, taux de service et coût,
-- pour repérer les décrochages et l'effet du pic de fin d'année.
CREATE OR REPLACE VIEW vue_suivi_transporteur_mois AS
SELECT
    m.annee_mois,
    m.annee,
    m.mois,
    t.transporteur,
    COUNT(*)                                   AS livraisons,
    AVG(f.a_temps)                             AS taux_a_temps,
    AVG(f.conforme)                            AS taux_otif,
    AVG(f.incident)                            AS taux_incident,
    SUM(f.cout_transport) / COUNT(*)           AS cout_par_livraison
FROM faits_livraisons f
JOIN dim_mois m ON m.mois_id = f.mois_id
JOIN dim_transporteur t ON t.transporteur_id = f.transporteur_id
GROUP BY m.annee_mois, m.annee, m.mois, t.transporteur;
