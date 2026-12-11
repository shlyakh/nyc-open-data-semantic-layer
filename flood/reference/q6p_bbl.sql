-- Q6p, accepted alternative: tract taken from the request's tax lot (311 bbl -> PLUTO
-- bct2020) instead of its location. Requests without a BBL drop out, so counts are lower.
SELECT t.boroct2020, t.geoid, t.ctlabel, t.boroname, count(DISTINCT r.unique_key) AS requests
FROM requests_311 r
JOIN pluto p ON p.bbl = r.bbl
JOIN census_tracts t ON t.boroct2020 = p.bct2020
WHERE r.descriptor IN ('Street Flooding (SJ)', 'Flooding on Street')
  AND r.created_date >= DATE '2026-01-01' AND r.created_date < DATE '2026-12-01'
GROUP BY ALL
ORDER BY requests DESC, t.boroct2020
LIMIT 1
