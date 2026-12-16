---
layout: page
title: gallery
permalink: /gallery/
description: photos from my travels and the people around me. Click a photo to view it.
nav: true
nav_order: 2
---
<div class="gallery">
{%- assign panels = "landscape,people" | split: "," -%}
{%- for key in panels -%}
  {%- assign sec = site.data.gallery[key] %}
  <section class="gallery-panel" data-gallery="{{ key }}">
    <header class="gallery-head">
      <h2>{{ sec.title }}</h2>
      <span class="gallery-meta">{{ sec.description }} · {{ sec.photos | size }} photos</span>
    </header>
    <div class="gallery-grid">
      {%- for p in sec.photos %}
      <a class="gallery-item" href="{{ p.full | relative_url }}" data-w="{{ p.w }}" data-h="{{ p.h }}"{% if p.location %} data-location="{{ p.location }}"{% endif %}>
        <img src="{{ p.thumb | relative_url }}" width="640" height="{{ p.h | times: 640 | divided_by: p.w }}" loading="lazy" decoding="async" alt="{{ p.location | default: sec.title }}">
      </a>
      {%- endfor %}
    </div>
  </section>
{%- endfor %}
</div>

<div class="lightbox" id="lightbox" hidden aria-modal="true" role="dialog" aria-label="Photo viewer">
  <button class="lb-btn lb-close" aria-label="Close">&times;</button>
  <button class="lb-btn lb-prev" aria-label="Previous photo">&#8249;</button>
  <figure class="lb-figure">
    <img class="lb-img" alt="">
    <figcaption class="lb-caption">
      <span class="lb-location"><i class="fa-solid fa-location-dot"></i> <span class="lb-place"></span></span>
      <span class="lb-count"></span>
    </figcaption>
  </figure>
  <button class="lb-btn lb-next" aria-label="Next photo">&#8250;</button>
</div>

<script defer src="{{ '/assets/js/gallery.js' | relative_url }}"></script>
