<?php
/** ChineseThings Smart Home theme functions. */
if (!defined('ABSPATH')) { exit; }
function cths_setup() {
    add_theme_support('title-tag'); add_theme_support('post-thumbnails'); add_theme_support('custom-logo');
    register_nav_menus(array('primary' => __('Primary navigation', 'chinesethings-smart-home')));
}
add_action('after_setup_theme', 'cths_setup');
function cths_assets() { wp_enqueue_style('cths-style', get_stylesheet_uri(), array(), '1.0.2'); }
add_action('wp_enqueue_scripts', 'cths_assets');
function cths_register_content() {
    register_post_type('cths_product', array('labels'=>array('name'=>__('Smart home products','chinesethings-smart-home'),'singular_name'=>__('Product','chinesethings-smart-home'),'add_new_item'=>__('Add product','chinesethings-smart-home')),'public'=>true,'publicly_queryable'=>false,'exclude_from_search'=>true,'show_in_nav_menus'=>false,'show_ui'=>true,'show_in_rest'=>true,'menu_icon'=>'dashicons-lightbulb','supports'=>array('title','editor','thumbnail','page-attributes')));
    register_post_type('cths_scene', array('labels'=>array('name'=>__('Home scenes','chinesethings-smart-home'),'singular_name'=>__('Scene','chinesethings-smart-home')),'public'=>true,'publicly_queryable'=>false,'exclude_from_search'=>true,'show_in_nav_menus'=>false,'show_ui'=>true,'show_in_rest'=>true,'menu_icon'=>'dashicons-admin-home','supports'=>array('title','thumbnail','page-attributes')));
}
add_action('init', 'cths_register_content');
function cths_meta() {
    foreach (array('protocol'=>'Protocol','connection'=>'Connection','controller'=>'Controller required','border_router'=>'Thread border router required') as $key=>$label) {
        register_post_meta('cths_product', '_cths_'.$key, array('type'=>'string','single'=>true,'show_in_rest'=>true,'sanitize_callback'=>'sanitize_text_field','auth_callback'=>function(){return current_user_can('edit_posts');}));
    }
    register_post_meta('cths_product','_cths_model',array('type'=>'string','single'=>true,'show_in_rest'=>true,'sanitize_callback'=>'sanitize_text_field','auth_callback'=>function(){return current_user_can('edit_posts');}));
    register_post_meta('cths_scene','_cths_scene_url',array('type'=>'string','single'=>true,'show_in_rest'=>true,'sanitize_callback'=>'esc_url_raw','auth_callback'=>function(){return current_user_can('edit_posts');}));
}
add_action('init','cths_meta');
function cths_product_fields() {
    add_meta_box('cths-specs',__('Compatibility details (leave unverified fields blank)','chinesethings-smart-home'),'cths_spec_box','cths_product','normal','default');
    add_meta_box('cths-scene-link',__('Scene destination','chinesethings-smart-home'),'cths_scene_box','cths_scene','normal','default');
}
add_action('add_meta_boxes','cths_product_fields');
function cths_scene_box($post) { wp_nonce_field('cths_save_scene','cths_scene_nonce'); echo '<p><label for="cths_scene_url">'.esc_html__('Destination URL (default: product section)','chinesethings-smart-home').'</label><br><input class="widefat" type="url" id="cths_scene_url" name="cths_scene_url" value="'.esc_attr(get_post_meta($post->ID,'_cths_scene_url',true)).'"></p>'; }
function cths_save_scene($post_id) { if(!isset($_POST['cths_scene_nonce']) || !wp_verify_nonce(sanitize_text_field(wp_unslash($_POST['cths_scene_nonce'])),'cths_save_scene') || (defined('DOING_AUTOSAVE')&&DOING_AUTOSAVE) || !current_user_can('edit_post',$post_id)) return; if(isset($_POST['cths_scene_url'])) update_post_meta($post_id,'_cths_scene_url',esc_url_raw(wp_unslash($_POST['cths_scene_url']))); }
add_action('save_post_cths_scene','cths_save_scene');
function cths_spec_box($post) {
    wp_nonce_field('cths_save_specs','cths_specs_nonce');
    $fields=array('model'=>'Model','protocol'=>'Protocol','connection'=>'Connection','controller'=>'Controller required','border_router'=>'Thread border router required');
    foreach ($fields as $key=>$label) { $value=get_post_meta($post->ID,'_cths_'.$key,true); echo '<p><label for="cths_'.$key.'">'.esc_html($label).'</label><br><input class="widefat" id="cths_'.$key.'" name="cths_'.$key.'" value="'.esc_attr($value).'" /></p>'; }
    echo '<p>'.esc_html__('Compatibility claims and certifications are not inferred. Enter only verified details.','chinesethings-smart-home').'</p>';
}
function cths_save_specs($post_id) {
    if (!isset($_POST['cths_specs_nonce']) || !wp_verify_nonce(sanitize_text_field(wp_unslash($_POST['cths_specs_nonce'])),'cths_save_specs') || (defined('DOING_AUTOSAVE')&&DOING_AUTOSAVE) || !current_user_can('edit_post',$post_id)) return;
    foreach (array('model','protocol','connection','controller','border_router') as $key) { $name='cths_'.$key; if(isset($_POST[$name])) update_post_meta($post_id,'_cths_'.$key,sanitize_text_field(wp_unslash($_POST[$name]))); }
}
add_action('save_post_cths_product','cths_save_specs');
function cths_settings() {
    register_setting('cths_home','cths_home',array('sanitize_callback'=>'cths_sanitize_settings'));
    add_settings_section('cths_main',__('Homepage content','chinesethings-smart-home'),'__return_false','cths_home');
    $labels=array('hero_title'=>'Hero title','hero_copy'=>'Hero introduction','hero_image'=>'Hero image URL (use Media Library URL)','hero_link_label'=>'Hero button label','hero_link_url'=>'Hero button URL','nav_link_label'=>'Header button label','nav_link_url'=>'Header button URL','seo_title'=>'SEO title','seo_description'=>'SEO description','robots_mode'=>'Homepage search visibility');
    foreach($labels as $key=>$label) add_settings_field($key,'<label for="cths_'.$key.'">'.esc_html($label).'</label>','cths_setting_field','cths_home','cths_main',array('key'=>$key,'multiline'=>in_array($key,array('hero_copy','seo_description'),true)));
}
add_action('admin_init','cths_settings');
function cths_sanitize_settings($values) { $out=array(); foreach(array('hero_title','hero_copy','hero_link_label','nav_link_label','seo_title','seo_description') as $key) $out[$key]=isset($values[$key])?sanitize_text_field($values[$key]):''; foreach(array('hero_image','hero_link_url','nav_link_url') as $key) $out[$key]=isset($values[$key])?esc_url_raw($values[$key]):''; $out['robots_mode']=isset($values['robots_mode'])&&$values['robots_mode']==='index'?'index':'noindex'; return $out; }
function cths_setting_field($args) { $options=get_option('cths_home',array()); $key=$args['key']; $value=isset($options[$key])?$options[$key]:''; if($key==='robots_mode') { $value=$value==='index'?'index':'noindex'; echo '<select id="cths_robots_mode" name="cths_home[robots_mode]"><option value="noindex"'.selected($value,'noindex',false).'>'.esc_html__('Discourage indexing (default)','chinesethings-smart-home').'</option><option value="index"'.selected($value,'index',false).'>'.esc_html__('Allow indexing','chinesethings-smart-home').'</option></select><p class="description">'.esc_html__('Allow indexing applies only when Settings → Reading does not discourage search engines. If a recognized SEO plugin is active, configure homepage robots there instead.','chinesethings-smart-home').'</p>'; return; } if($args['multiline']) printf('<textarea class="large-text" rows="3" id="cths_%1$s" name="cths_home[%1$s]">%2$s</textarea>',esc_attr($key),esc_textarea($value)); else printf('<input class="regular-text" id="cths_%1$s" name="cths_home[%1$s]" value="%2$s">',esc_attr($key),esc_attr($value)); }
function cths_menu() { add_theme_page(__('ChineseThings homepage','chinesethings-smart-home'),__('ChineseThings homepage','chinesethings-smart-home'),'edit_theme_options','cths-home','cths_settings_page'); }
add_action('admin_menu','cths_menu');
function cths_settings_page() { echo '<div class="wrap"><h1>'.esc_html__('ChineseThings homepage','chinesethings-smart-home').'</h1><form method="post" action="options.php">'; settings_fields('cths_home'); do_settings_sections('cths_home'); submit_button(); echo '</form><p>'.esc_html__('Scenes and products are managed in the dashboard menus. Choose the page named Home as the static front page under Settings → Reading.','chinesethings-smart-home').'</p></div>'; }
function cths_has_seo_plugin() {
    $active=(array)get_option('active_plugins',array());
    if(is_multisite()) $active=array_merge($active,array_keys((array)get_site_option('active_sitewide_plugins',array())));
    foreach($active as $plugin) if(preg_match('~^(wordpress-seo/|seo-by-rank-math/|all-in-one-seo-pack(-pro)?/|wp-seopress/|the-seo-framework/|autodescription/|slim-seo/|squirrly-seo/|smartcrawl-seo/)~',$plugin)) return true;
    return false;
}
function cths_remove_core_canonical() { if(!cths_has_seo_plugin()) remove_action('wp_head','rel_canonical'); }
add_action('wp_head','cths_remove_core_canonical',0);
function cths_seo() {
    if(cths_has_seo_plugin() || is_404() || is_search() || is_archive()) return;
    if(is_front_page()) {
        $options=get_option('cths_home',array());
        $description=!empty($options['seo_description']) ? $options['seo_description'] : '';
        if($description==='' && is_page()) {
            $post=get_queried_object();
            $description=has_excerpt($post) ? get_the_excerpt($post) : wp_trim_words(wp_strip_all_tags(strip_shortcodes($post->post_content)), 30, '');
        } elseif($description==='') {
            $description=cths_home_value('hero_copy',__('Explore connected essentials designed to bring comfort, clarity and calm to everyday spaces.','chinesethings-smart-home'));
        }
        $canonical=home_url('/');
    } elseif(is_singular()) {
        $post=get_queried_object();
        $description=has_excerpt($post) ? get_the_excerpt($post) : wp_trim_words(wp_strip_all_tags(strip_shortcodes($post->post_content)), 30, '');
        $canonical=get_permalink($post);
    } else { return; }
    if($description!=='') echo '<meta name="description" content="'.esc_attr($description).'">' . "\n";
    echo '<link rel="canonical" href="'.esc_url($canonical).'">' . "\n";
}
add_filter('pre_get_document_title','cths_document_title');
function cths_document_title($title) { if(!is_front_page() || cths_has_seo_plugin()) return $title; $options=get_option('cths_home',array()); return !empty($options['seo_title']) ? $options['seo_title'] : $title; }
add_action('wp_head','cths_seo',1);
function cths_robots($robots) {
    if(cths_has_seo_plugin()) return $robots;
    if(!get_option('blog_public')) {
        $robots['noindex']=true; $robots['nofollow']=true;
        unset($robots['index'],$robots['follow']);
        return $robots;
    }
    if(function_exists('is_product_category') && is_product_category()) {
        $category=get_queried_object();
        if($category instanceof WP_Term && $category->taxonomy==='product_cat' && (int)$category->count===0) {
            $robots['noindex']=true; $robots['follow']=true;
            unset($robots['index'],$robots['nofollow']);
        }
        return $robots;
    }
    if(is_404()) {
        $robots['noindex']=true; unset($robots['index']); return $robots;
    }
    if(!is_front_page()) return $robots;
    $options=get_option('cths_home',array());
    if(isset($options['robots_mode']) && $options['robots_mode']==='index') { unset($robots['noindex'],$robots['index'],$robots['nofollow'],$robots['follow']); return $robots; }
    $robots['noindex']=true; $robots['nofollow']=false; unset($robots['index'],$robots['follow']); return $robots;
}
add_filter('wp_robots','cths_robots');
function cths_repair_guide_links($content) {
    if(!is_singular('page')) return $content;
    $page=get_queried_object();
    if(!$page instanceof WP_Post) return $content;
    $replacements=array();
    if($page->post_name==='compatibility-guide') $replacements['product-category/window-coverings']=home_url('/#coming-soon');
    if($page->post_name==='security-automation') $replacements['#choose-compatible-devices']=home_url('/#compatibility');
    if(!$replacements) return $content;
    return preg_replace_callback('~(href=["\'])([^"\']+)(["\'])~i',static function($matches) use($replacements) {
        $url=html_entity_decode($matches[2],ENT_QUOTES,'UTF-8');
        $path=trim((string)parse_url($url,PHP_URL_PATH),'/');
        $fragment=(string)parse_url($url,PHP_URL_FRAGMENT);
        foreach($replacements as $needle=>$replacement) {
            if(($needle[0]==='#' && $path==='' && $fragment===substr($needle,1)) || ($needle[0]!=='#' && $path===$needle)) return $matches[1].esc_url($replacement).$matches[3];
        }
        return $matches[0];
    },$content);
}
add_filter('the_content','cths_repair_guide_links',20);
function cths_sitemap_provider($provider,$name) { return $name==='users' ? false : $provider; }
add_filter('wp_sitemaps_add_provider','cths_sitemap_provider',10,2);
function cths_home_value($key,$fallback) { $options=get_option('cths_home',array()); return isset($options[$key]) && $options[$key]!=='' ? $options[$key] : $fallback; }
function cths_product_card($post_id) {
    $image=get_the_post_thumbnail($post_id,'large',array('loading'=>'lazy')); $specs=array('Protocol'=>'protocol','Connection'=>'connection','Controller'=>'controller','Thread border router'=>'border_router');
    echo '<article class="product-card"><div class="product-image">'.($image?:'<span class="image-placeholder">'.esc_html__('Product image coming soon','chinesethings-smart-home').'</span>').'</div><div class="product-info"><h3 class="product-title">'.esc_html(get_the_title($post_id)).'</h3><p>'.esc_html(get_the_excerpt($post_id)).'</p><ul class="spec-list">';
    $model=get_post_meta($post_id,'_cths_model',true); if($model) echo '<li>'.esc_html__('Model:','chinesethings-smart-home').' '.esc_html($model).'</li>';
    foreach($specs as $label=>$key) { $value=get_post_meta($post_id,'_cths_'.$key,true); if($value) echo '<li>'.esc_html($label).': '.esc_html($value).'</li>'; } echo '</ul></div></article>';
}
