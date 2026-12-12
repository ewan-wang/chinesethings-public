<?php

declare(strict_types=1);

$siteUrl = getenv('WORDPRESS_SITE_URL');
$adminUser = getenv('WORDPRESS_ADMIN_USER');
$adminPassword = getenv('WORDPRESS_ADMIN_PASSWORD');
$adminEmail = getenv('WORDPRESS_ADMIN_EMAIL');

if (!$siteUrl || !$adminUser || !$adminPassword || !$adminEmail) {
    fwrite(STDERR, "Required WordPress bootstrap settings are missing\n");
    exit(1);
}

$url = parse_url($siteUrl);
if (!is_array($url) || !isset($url['scheme'], $url['host']) || !in_array($url['scheme'], ['http', 'https'], true)) {
    fwrite(STDERR, "WORDPRESS_SITE_URL must be an absolute HTTP(S) URL\n");
    exit(1);
}

$_SERVER['HTTP_HOST'] = $url['host'] . (isset($url['port']) ? ':' . $url['port'] : '');
$_SERVER['REQUEST_URI'] = '/';
// wp-load.php otherwise redirects to install.php and exits when the database
// is empty, preventing this CLI bootstrap from reaching wp_install().
define('WP_INSTALLING', true);
if ($url['scheme'] === 'https') {
    $_SERVER['HTTPS'] = 'on';
}

require '/var/www/html/wp-load.php';
require_once ABSPATH . 'wp-admin/includes/upgrade.php';

$theme = wp_get_theme('chinesethings-smart-home');
if (($argv[1] ?? '') === '--check') {
    exit(is_blog_installed() && $theme->exists() && get_option('stylesheet') === 'chinesethings-smart-home' ? 0 : 1);
}

if (!is_blog_installed()) {
    wp_install('ChineseThings', $adminUser, $adminEmail, true, '', $adminPassword);
}

if (!$theme->exists()) {
    fwrite(STDERR, "ChineseThings theme is missing from the WordPress installation\n");
    exit(1);
}

switch_theme('chinesethings-smart-home');
if (get_option('stylesheet') !== 'chinesethings-smart-home') {
    fwrite(STDERR, "ChineseThings theme activation did not complete\n");
    exit(1);
}
