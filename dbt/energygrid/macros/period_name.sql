{# 2026 was held back until the design was locked. See docs/model_card.md. #}
{% macro period_name(issued_at) -%}
    case when {{ issued_at }} >= timestamptz '2026-01-01 00:00+00' then 'test' else 'validation' end
{%- endmacro %}
