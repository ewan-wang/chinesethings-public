<?php get_header(); ?>
<main id="main" class="wrap section">
<?php while (have_posts()) : the_post(); ?>
<article <?php post_class(); ?>><?php $content=apply_filters('the_content',get_the_content()); $normalize_heading=static function($text) { return trim(preg_replace('/\s+/u',' ',html_entity_decode(wp_strip_all_tags($text),ENT_QUOTES|ENT_HTML5,get_bloginfo('charset')?:'UTF-8'))); }; $title=$normalize_heading(get_the_title()); $has_title_h1=false; if(preg_match_all('~<h1\b[^>]*>(.*?)</h1>~is',$content,$headings)) { foreach($headings[1] as $heading) { if($normalize_heading($heading)===$title) { $has_title_h1=true; break; } } } if(!$has_title_h1): ?><h1><?php echo esc_html($title); ?></h1><?php endif; ?><div class="entry-content"><?php echo $content; ?></div></article>
<?php endwhile; ?>
</main>
<?php get_footer(); ?>
