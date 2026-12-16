---
layout: page
title: gallery
permalink: /gallery/
description: photos from my travels and the people around me.
nav: true
nav_order: 2
---
{%- comment -%}
Two cards; each shows its photos drifting by in three columns (pure CSS animation,
paused for prefers-reduced-motion). Clicking a card opens that series' page.
{%- endcomment -%}
<div class="gallery-cards">
{%- assign series = "landscape,people" | split: "," -%}
{%- for key in series -%}
  {%- assign sec = site.data.gallery[key] -%}
  {%- assign total = sec.photos | size -%}
  {%- assign step = total | divided_by: 18 -%}
  {%- if step < 1 %}{% assign step = 1 %}{% endif %}
  <a class="gallery-card" href="{{ '/gallery/' | append: key | append: '/' | relative_url }}" aria-label="Open {{ sec.title }} ({{ sec.photos | size }} photos)">
    <div class="gallery-reel" aria-hidden="true">
      {%- for c in (0..2) %}
      <div class="reel-col reel-col-{{ c }}">
        <div class="reel-track">
          {%- for rep in (1..2) %}
          {%- for p in sec.photos -%}
            {%- assign i = forloop.index0 -%}
            {%- assign pick = i | modulo: step -%}
            {%- assign k = i | divided_by: step -%}
            {%- assign col = k | modulo: 3 -%}
            {%- if pick == 0 and col == c and k < 18 %}
          <img src="{{ p.thumb | relative_url }}" width="640" height="{{ p.h | times: 640 | divided_by: p.w }}" alt="" decoding="async">
            {%- endif -%}
          {%- endfor %}
          {%- endfor %}
        </div>
      </div>
      {%- endfor %}
    </div>
    <div class="gallery-card-label">
      <h2>{{ sec.title }}</h2>
      <p>{{ sec.description }} · {{ sec.photos | size }} photos</p>
      <span class="gallery-card-cta">View all <span aria-hidden="true">&rarr;</span></span>
    </div>
  </a>
{%- endfor %}
</div>
