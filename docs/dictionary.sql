SELECT c.owner, c.table_name, c.column_name, c.data_type, c.nullable,
       c.data_length, c.data_precision, c.data_scale, c.num_distinct, c.num_nulls,
       t.num_rows, t.last_analyzed, k.kind, k.key_name, k.pos, k.key_size, k.ref_table, k.ref_column, k.direction
FROM all_tab_columns c
LEFT JOIN all_tables t ON t.owner=c.owner AND t.table_name=c.table_name
LEFT JOIN (
 SELECT a.owner,a.table_name,b.column_name,a.constraint_type kind,a.constraint_name key_name,
        b.position pos,COUNT(*) OVER (PARTITION BY a.owner,a.constraint_name) key_size,r.owner||'.'||r.table_name ref_table,r.column_name ref_column, null direction
 FROM all_constraints a JOIN all_cons_columns b
 ON a.owner=b.owner AND a.constraint_name=b.constraint_name
 LEFT JOIN all_cons_columns r ON r.owner=a.r_owner AND r.constraint_name=a.r_constraint_name AND r.position=b.position
 WHERE a.constraint_type IN ('P','U','R') AND a.status='ENABLED' AND a.validated='VALIDATED' AND (a.constraint_type='R' OR a.deferrable='NOT DEFERRABLE')
 UNION ALL
 SELECT table_owner,table_name,column_name,'I',index_owner||'.'||index_name,column_position,null,null,null,descend
 FROM all_ind_columns
) k ON k.owner=c.owner AND k.table_name=c.table_name AND k.column_name=c.column_name
WHERE c.owner=:owner AND c.table_name LIKE :table_pattern
ORDER BY c.table_name,c.column_id,k.kind,k.key_name
