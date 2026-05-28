SELECT
    idcaso,
    produto,
    numero,
    assunto,
    status,
    tipo,
    XMLSERIALIZE(
        CONTENT XMLAGG(
            XMLELEMENT(
                e,
                TO_CLOB(comentario_formatado)
            )
            ORDER BY datahora
        )
        AS CLOB
    ) AS comentarios
FROM (
    SELECT
        caso.idcaso,
        prod.descricao AS produto,
        caso.numero,
        caso.assunto,
        (
            SELECT crmtipocaso.nome
            FROM crmtipocaso
            WHERE crmtipocaso.idtipocaso = caso.idtipocaso
        ) AS tipo,
        CASE caso.status
            WHEN 0 THEN 'ABERTO'
            WHEN 1 THEN 'SOLUCIONADO'
            WHEN 2 THEN 'FINALIZADO'
            ELSE 'OUTRO'
        END AS status,
        coment.datahora,
        TO_CHAR(coment.datahora, 'DD/MM/YYYY HH24:MI')
        || ' - '
        || TO_CLOB(DBMS_LOB.SUBSTR(coment.texto, 3900, 1))
        || CHR(10) || CHR(10)
        AS comentario_formatado
    FROM crmcaso caso
    INNER JOIN crmproduto prod
        ON prod.idproduto = caso.idproduto
    LEFT JOIN (
        SELECT
            c.idcaso,
            c.texto,
            c.datahora
        FROM crmcasocoment c
        UNION ALL
        SELECT
            r.idcaso,
            r.texto,
            r.datahora
        FROM crmcasocomentrespost r
    ) coment
        ON coment.idcaso = caso.idcaso
    WHERE caso.data BETWEEN '01/01/2026' AND '31/12/2026'
    AND caso.idproduto IN (53,54)
--      AND caso.idproduto IN (
--            1,2,15,16,17,18,36,40,57,60,64,74,75,76,
--            126695,126696,127006,128380,
--            161926,161927,161928,161929,
--            161930,161931,161932,161933
--      )
) WHERE 1=1
-- AND TIPO NOT IN ('Serviço', 'Evolução')
AND TIPO NOT IN ('Serviço') 
GROUP BY
    idcaso,
    produto,
    numero,
    assunto,
    status,
    tipo;