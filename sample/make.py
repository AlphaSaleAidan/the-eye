"""Writes sample/chats/*.jsonl: made-up Claude Code transcripts of an invented person, Mara Quill, who sells handmade kites.
Everything here is fiction, including the "secrets". Run: python3 sample/make.py (same bytes every time).

A choice is (kind, answer class, assistant says, Mara types)
or, as a question form, (kind, answer class, assistant says, question, header, ["label|description", ...], answer[, multiSelect]).
A form answer is an option number (0 = the recommended one), a list of numbers, or Mara's own words.
("chat", Mara types, assistant says) is ordinary talk and orders. Kind "fact" is not a choice."""
import datetime as dt
import json
import pathlib
import uuid

# planted so tests can check they are hidden; all fake
PLANTED = [
    'Kite!Demo2026x',
    'kitekey_9fQ2xLm7RtV4bNc8WzHd3KpY6sJa',
    '4242 4242 4242 4242',
    'juniper.hale@example.com',
    '202-555-0142',
    '48 Marlow Harbor Lane',
]
PASSWORD, KEY, CARD, EMAIL, PHONE, STREET = PLANTED

SESSIONS = [
('2026-03-02T09:10', [
 ('chat', 'hi, i make kites by hand and i need a website for the shop. and later somthing so ppl can book a workshop',
  'Happy to help. We can start with a small shop site and add the booking app once the shop works.'),
 ('plan', 'yes', 'I suggest we do the shop pages first and leave booking for after. Start with the shop?', 'What should we build first?', 'Order',
  ['Shop first (Recommended)|Booking comes later', 'Booking first|Workshops before kites', 'Both together|One bigger launch'], 0),
 ('build', 'option', 'For the first version I can sketch the structure a few ways.', 'How big should the first version be?', 'Scope',
  ['Home, shop, about, contact (Recommended)|Four pages, the usual set', 'Just one page|Kites, price and a contact line', 'Full shop with accounts|Logins, wishlists, order history'], 1),
 ('look', 'yes', "You mentioned flying at dusk. I'd go with a dark navy background and warm orange buttons so the kite photos glow. Want me to mock that up as a preview?", 'yes show me first pls'),
 ('fact', '-', 'What is the shop called?', 'quill kites'),
 ('wording', 'changed', 'For the headline I propose: "Handmade kites, built to fly for years." Shall I use it?', 'shorter. just "Kites made by hand."'),
 ('look', 'yes', 'The preview has one large photo at the top and the kites in a simple grid below. Keep that layout?', 'yep keep it, simple is good'),
 ('build', 'no', 'Many shops show a newsletter pop-up after a few seconds to collect emails. Should I add one?', 'no. no popups ever'),
 ('process', 'yes', 'The site is small, so plain HTML and CSS with no framework would be enough. Go with that?', 'What should the site be built with?', 'Tooling',
  ['Plain HTML and CSS (Recommended)|Nothing to maintain', 'A site builder|You edit in a browser', 'A web framework|More room to grow'], 0),
 ('look', 'option', 'For the headline font there are a couple of directions.', 'Which font style do you want for headings?', 'Font',
  ['Clean sans-serif (Recommended)|Modern and easy to read', 'Soft serif|A bit more crafted', 'Handwritten|Looks personal, harder to read'], 1),
 ('wording', 'yes', 'The button under each kite could say "See this kite". OK?', 'thats fine'),
 ('money', 'changed', 'A domain for quillkites is about $12 a year, or $30 for three years. Should I note the three year one for you to buy?', 'one year. ill see how it goes'),
 ('chat', 'ok gotta glue some spars, back later', 'No problem. The preview will be waiting.'),
]),
('2026-03-09T19:40', [
 ('chat', 'back. had a look at the preview on my phone', 'Good. I can go through what to adjust one item at a time.'),
 ('look', 'yes', 'On phones the grid gets cramped at two columns. I suggest one kite per row on small screens. Want me to change it and send a preview?', 'ya, preview then ill say'),
 ('wording', 'changed', 'For the about page I drafted: "Quill Kites is a passion project dedicated to the timeless art of flight." Use that?', 'Which about line should I use?', 'About',
  ['Use my draft (Recommended)|A passion project, timeless art of flight', 'Shorter draft|Kites built by hand, one at a time'], 'too fancy. "I build kites at my kitchen table." thats it'),
 ('build', 'yes', 'A short size guide on each kite page would cut down questions from buyers. Add a three line one?', 'yes good idea, short'),
 ('plan', 'changed', 'Next I can do the about page, the contact page and the kite pages all today. Sound good?', 'How much should I do today?', 'Today',
  ['All three pages (Recommended)|About, contact and kite pages', 'Kite pages and contact|Two of them'], 'just the kite pages today. one thing at a time'),
 ('build', 'option', 'Buyers need a way to order.', 'How should people order a kite?', 'Ordering',
  ['Card checkout on the site (Recommended)|Pay online right away', 'Order form that emails you|You reply with payment details', 'Phone only|They call you'], 1),
 ('wording', 'yes', 'For the order form button I propose "Send my order". Good?', 'yes'),
 ('money', 'no', 'A paid photo editor at $15 a month would clean up your kite photos faster. Want me to set it up?', 'no not paying for that. my phone does ok'),
 ('look', 'option', 'For the photo backgrounds I can treat them a few ways.', 'How should the kite photos be shown?', 'Photos',
  ['Plain cut-out on navy (Recommended)|Clean and consistent', 'Your original outdoor shots|Sky and grass behind them', 'Studio style white box|Catalog look'], 1),
 ('process', 'yes', 'I can resize the photos with a small script so you do not have to do them by hand. Should I?', 'sure do that'),
]),
('2026-03-17T08:55', [
 ('chat', 'you said the pictures were resized but two are still huge. did you even check??', "You're right, I said done without checking. I have now opened every page and all the photos load at the right size."),
 ('process', 'yes', 'From now on I will open the page and look before I say something is done. Does that work for you?', 'yes please. check then tell me'),
 ('plan', 'yes', 'The order form is next, then the about page. Keep that order?', 'yes form then about'),
 ('wording', 'yes', 'The thank you note could read "Got it. I will write to you soon." Use it?', 'ya thats me'),
 ('chat', f'fyi for testing use a fake buyer, juniper, {EMAIL}', 'Thanks, I will use that for the test order only.'),
 ('message', 'no', 'I can send a test order confirmation to that address now to check delivery. Send it?', 'no dont send anything to ppl. send the test to me'),
 ('look', 'yes', 'The form fields look small on phones. I suggest making them taller, with a preview first. OK?', 'preview yes'),
 ('delete', 'changed', 'There are 14 old draft photos in the folder that the site does not use. Delete them?', 'dont delete, move them to a folder called old'),
 ('wording', 'option', 'The contact page needs a heading.', 'Which heading for the contact page?', 'Heading',
  ['Get in touch (Recommended)|Standard', 'Write to me|Personal and short', 'We would love to hear from you|Friendly, longer'], 1),
 ('plan', 'yes', 'Before the booking app, I would finish the shop and put it online. Agree?', 'agree'),
 ('wording', 'changed', 'For shipping I wrote "Ships in 3 to 5 business days." Keep that?', 'say 1 to 2 weeks, i build them after the order'),
]),
('2026-03-26T12:20', [
 ('chat', f'i made the admin login for the order page. the admin password is {PASSWORD} so you can test it',
  'Got it. I will use it for testing and keep it out of the code.'),
 ('build', 'yes', 'The admin page only needs a list of orders with a "shipped" tick box. Build just that?', 'yes just that'),
 ('look', 'yes', 'For the admin list I would use a plain table, newest order first. Fine?', 'fine by me'),
 ('process', 'option', 'Orders have to be stored somewhere.', 'Where should orders be kept?', 'Storage',
  ['Small hosted database (Recommended)|Reliable, free tier', 'A spreadsheet|You can open and read it yourself', 'Email only|No storage at all'], 1),
 ('plan', 'changed', 'I can put the shop online this Friday. Shall I plan for that?', 'When should the shop go online?', 'Launch',
  ['This Friday (Recommended)|Ready for the weekend', 'Next Wednesday|A few more days of checks'], 'make it monday. fridays are market day'),
 ('money', 'yes', 'The free hosting plan is enough for your traffic. Stay on free?', 'yes free'),
 ('wording', 'no', 'I could add the line "Trusted by hundreds of happy flyers" under the headline. Add it?', 'no thats not true ive sold like 40'),
 ('chat', 'what colour was the orange again', 'It is #E8863A, the same one on every button.'),
]),
('2026-04-04T17:05', [
 ('chat', f'payment links now. heres the test key {KEY}', 'Thanks. I will keep it in an environment file that is not committed.'),
 ('build', 'yes', 'Since you take orders by form, a payment link you send by hand is the simplest way. Set it up like that?', 'yes simplest'),
 ('money', 'changed', 'For shipping I suggest a flat $9 on every order. Use $9?', 'What should shipping cost?', 'Shipping',
  ['$9 flat (Recommended)|Covers most parcels', 'Free|Build it into the price', 'Real carrier rate|Varies by buyer'], '$7. and free over 80'),
 ('process', 'yes', f'To test the link I will use the standard test card in sandbox mode. You typed {CARD} before, shall I use that one?', 'Which card should the sandbox test use?', 'Test card',
  ['The one you typed (Recommended)|The standard test number', 'A declining test card|Check the error path'], 0),
 ('live', 'changed', 'The shop passes my checks on phone and laptop. Put it online today?', 'When should the shop go live?', 'Go live',
  ['Today (Recommended)|It passes the checks', 'Tomorrow|One more look'], 'sunday morning. its quiet then'),
 ('plan', 'yes', 'After launch the first job is fixing whatever buyers trip on, then booking. Good?', 'yep'),
 ('wording', 'option', 'The order email to the buyer needs a subject.', 'Which subject line?', 'Subject',
  ['Your Quill Kites order (Recommended)|Clear and plain', 'Got your order!|Cheerful', 'Your kite is on the workbench|Playful'], 2),
 ('look', 'yes', 'The checkout note sits in a grey box that looks like an error. I suggest plain text instead, preview first?', 'yeah show me'),
 ('message', 'changed', 'Should buyers get an email when the order is received and another when it ships?', 'only when it ships. one email is enough'),
 ('delete', 'yes', 'The three test orders are still in the sheet. Remove them before launch?', 'yes clear the tests'),
]),
('2026-04-13T10:30', [
 ('chat', 'first real order came in!!', 'Congratulations. It is in the sheet and the form worked as expected.'),
 ('plan', 'option', 'With the shop live there are a few things we could do next.', 'What should come next?', 'Next',
  ['Booking app for workshops (Recommended)|The bigger item on your list', 'Fix small shop problems|Spacing and one broken link', 'Write kite care page|Helps buyers'], 1),
 ('build', 'yes', 'The broken link is on the about page. I fix that one first and nothing else?', 'yes one thing'),
 ('wording', 'yes', 'For the care page title, "Looking after your kite". OK?', 'nice yes'),
 ('build', 'option', 'The care page can be done a few ways.', 'What goes on the care page?', 'Care page',
  ['Full guide with sections (Recommended)|Storage, repair, washing, wind', 'Five short tips|One screen', 'Printable card in the box|No web page'], 1),
 ('wording', 'changed', 'First tip: "Always ensure your kite is completely dry before storage." Keep?', '"dry it before you pack it". talk like a person'),
 ('process', 'no', 'I could have a second AI assistant review the wording before you see it. Set that up?', 'no, just you. and read it yourself'),
 ('money', 'yes', 'The domain renewal is set to auto. Turn auto renew off so nothing charges without you seeing it?', 'yes turn it off'),
 ('plan', 'changed', 'I will do the care page now and the photo fixes right after. OK?', 'care page only today'),
 ('look', 'yes', 'The tips could be laid out in different ways.', 'How should the tips look?', 'Tips',
  ['Numbered list (Recommended)|Simple', 'Cards with little drawings|More visual', 'Fold-out questions|Hidden until tapped'], 0),
 ('message', 'yes', 'The new buyer asked about delivery in the form. Should I draft a reply for you to send yourself?', 'draft yes, i send'),
 ('wording', 'yes', 'Draft: "Hi! Your kite should reach you in about 10 days." Good to go?', 'good ill send it'),
]),
('2026-04-24T20:15', [
 ('chat', 'my sister says the dark site looks like a nightclub. i think shes right', 'That is fair feedback. A light version would also show the darker kites better.'),
 ('look', 'yes', 'I can make a light version with an off-white background and keep the orange. Preview it first?', 'yes light. preview'),
 ('look', 'yes', 'In the preview the text is dark navy on off-white. Keep navy for text?', 'yes that reads way better'),
 ('look', 'changed', 'Should I keep a dark mode toggle for people who like the old one?', 'no toggle, just light. drop the dark stuff'),
 ('look', 'option', 'The off-white can lean a few ways.', 'Which background tone?', 'Background',
  ['Warm cream (Recommended)|Soft, suits the orange', 'Pale sky blue|Feels outdoors', 'Pure white|Very plain'], 1),
 ('look', 'yes', 'With pale blue, the header bar is no longer needed. Remove it so the page is simpler?', 'remove it'),
 ('live', 'yes', 'The light version is checked on phone and laptop. Put it live now?', 'yes go'),
 ('chat', 'and dont ask me about the toggle again', 'Understood, the toggle is gone for good.'),
 ('plan', 'no', 'While the site is fresh, should we start an Instagram feed section this week?', 'no. not this week, not on the site'),
 ('delete', 'yes', 'The old dark styles are still in the code. Delete them now that light is live?', 'yes delete'),
]),
('2026-05-02T09:45', [
 ('chat', "ok now the workshop booking. saturdays in my garage, max 6 ppl. i never work weekends btw so no weekend launches or fixes",
  'Noted: workshops run Saturdays, and all releases and fixes happen on weekdays.'),
 ('plan', 'yes', 'I would build the date list first, then sign up, then reminders. In that order?', 'yes that order, one at a time'),
 ('build', 'yes', 'The first version can be a list of dates with seats left and a sign up button. Just that?', 'just that yes'),
 ('build', 'no', 'Should people create an account to manage their bookings?', 'no accounts. nobody wants another password'),
 ('build', 'option', 'Payment for the workshop could work in a few ways.', 'How do people pay for a workshop?', 'Payment',
  ['Pay in full online (Recommended)|Fewer no-shows', 'Pay at the door|Nothing to set up', 'Deposit online|Rest on the day'], 2),
 ('money', 'changed', 'For the deposit I suggest $20 of the $60 price. Use $20?', 'How big should the deposit be?', 'Deposit',
  ['$20 (Recommended)|A third of the price', '$30|Half', '$10|Small hold'], '15'),
 ('process', 'yes', 'I can reuse the sheet for bookings instead of adding a new database. Do that?', 'yes reuse'),
 ('look', 'yes', 'The booking page will use the same light style as the shop, with a preview before it goes anywhere. OK?', 'ok'),
 ('wording', 'changed', 'Button text: "Reserve your spot now!" Use it?', 'no ! and no now. "Book a seat"'),
 ('look', 'yes', 'Dates can be shown a few ways.', 'How should the workshop dates look?', 'Dates',
  ['Simple list (Recommended)|One date per line', 'Month calendar|Full grid', 'Large cards|One card per date with photo'], 0),
 ('wording', 'yes', 'Next to each date: "3 seats left". Good wording?', 'ya that works'),
 ('build', 'changed', 'I plan to open bookings for the next three months of Saturdays. Three months?', 'How far ahead should bookings open?', 'Dates',
  ['Three months (Recommended)|About twelve Saturdays', 'One month|Four Saturdays'], 'just 4 dates. i get tired'),
 ('wording', 'option', 'A full date needs a label.', 'What should a full date say?', 'Full',
  ['Full (Recommended)|Plain', 'Sold out|Shop wording', 'Join the waiting list|Adds a list to manage'], 1),
]),
('2026-05-11T13:00', [
 ('chat', f'a woman wants to book by phone, her number is {PHONE}. can you put her in', 'I have added her to the sheet for the first date and marked it as a phone booking.'),
 ('message', 'no', 'Should I send her a text confirmation from the booking system?', 'Send her a text from the booking system?', 'Text',
  ['Send the text (Recommended)|Date and time', 'Do not send|You contact her'], 'no ill call her mysel'),
 ('build', 'yes', 'A way for you to add phone bookings on the admin page would save asking me. Add it?', 'yes that helps'),
 ('plan', 'changed', 'Next I would do reminder emails, this week. Go ahead?', 'next week. this week i have 3 orders to build'),
 ('wording', 'yes', 'The sign up form asks "Name", "Email" and "How many seats?". Good?', 'good'),
 ('look', 'changed', 'I suggest a photo of the garage workshop at the top of the booking page. Add one?', 'photo of a finished kite instead. garage is a mess'),
 ('build', 'no', 'A countdown timer to the next workshop would create some urgency. Add it?', 'Add a countdown to the next workshop?', 'Timer',
  ['Add a countdown (Recommended)|Creates some urgency', 'Leave it off|Dates only'], 'no. pushy'),
 ('process', 'yes', 'I will test a booking end to end myself before telling you it works. OK?', 'yes finally lol'),
 ('build', 'yes', 'Kids may come along.', 'How do you want to handle children?', 'Kids',
  ['Age 10 and up with an adult (Recommended)|A clear rule', 'Adults only|Simplest to run', 'Any age|You decide on the day'], 0),
 ('wording', 'yes', 'For the rule line: "Ages 10+ with an adult." OK?', 'perfect'),
 ('plan', 'yes', 'I have two small jobs ready.', 'Which one first?', 'Order',
  ['Admin phone booking (Recommended)|You need it now', 'Care page photos|Nice to have', 'Both together|Faster overall'], 0),
 ('chat', 'thats all for today', 'Sounds good. The phone booking box is the only thing I will touch next.'),
]),
('2026-05-20T11:25', [
 ('chat', f'put the workshop address on the confirmation: {STREET}, garage door on the left', 'Added to the confirmation message only, so it is not public on the site.'),
 ('build', 'yes', 'Showing the address only after booking keeps it private. Keep it that way?', 'yes keep private'),
 ('plan', 'yes', 'Reminders are next. Start them now?', 'yes reminders only'),
 ('build', 'changed', 'I suggest a reminder email three days before and another on the morning. Both?', 'When should reminders go out?', 'Reminders',
  ['Three days before and that morning (Recommended)|Two emails', 'Three days before|One email', 'Morning of|One email'], 'one. the day before'),
 ('wording', 'yes', 'Reminder subject: "Kite workshop tomorrow". Good?', 'yes good'),
 ('process', 'yes', 'The reminders need something to send them.', 'What should send the reminders?', 'Sender',
  ['A free scheduled job on your host (Recommended)|Nothing new to sign up for', 'A paid email service|More features', 'You send them by hand|No setup'], 0),
 ('message', 'yes', 'I can send one test reminder to your own address so you see it. Send it to you only?', 'yes to me only'),
 ('wording', 'option', 'The reminder needs a sign off.', 'How should it be signed?', 'Sign off',
  ['Mara (Recommended)|Just your name', 'The Quill Kites team|Sounds bigger', 'Happy flying, Mara|A bit warmer'], 2),
 ('build', 'yes', 'People should be able to cancel by replying to the email, with no cancel page. Fine?', 'fine'),
 ('look', 'yes', 'The seats left text is light grey and hard to read on blue. Darken it and show you a preview?', 'darken yes, show'),
 ('plan', 'changed', 'After reminders, shall I do gift vouchers?', 'after june. not yet'),
]),
('2026-05-29T16:35', [
 ('chat', 'booking works on my phone!! can it go out this weekend', 'It can. You said no weekend work, so I want to be sure of the timing before anything goes live.'),
 ('live', 'changed', 'I can release the booking page on Monday morning. Monday?', 'When should booking be released?', 'Release',
  ['Monday morning (Recommended)|A weekday, as you asked', 'Tuesday morning|Extra day of testing'], 'no saturday, ppl are off and will see it'),
 ('live', 'yes', 'Saturday 9am then, after one more test booking. Confirm?', 'yes sat 9'),
 ('wording', 'yes', 'On the home page I would add one line: "Saturday workshops are open." Add it?', 'add it'),
 ('build', 'no', 'When someone leaves the booking page I could ask "Are you sure?". Add that?', 'no popups!!'),
 ('message', 'changed', 'Should I email all past buyers about the workshops today?', 'Email past buyers about workshops?', 'Buyers',
  ['Email them all today (Recommended)|One short note', 'Skip it|Site mention only'], 'ill write to a few myself. you send nothing'),
 ('plan', 'yes', 'Today I only finish the release checklist. Nothing else, right?', 'right nothing else'),
 ('process', 'yes', 'I will click through the whole booking on the live page after release and report what I saw. Good?', 'yes and screenshot it'),
 ('wording', 'option', 'The menu needs a name for the booking page.', 'What should the menu item say?', 'Menu',
  ['Workshops (Recommended)|Says what it is', 'Book|Shortest', 'Learn to make kites|Descriptive, long'], 1),
 ('delete', 'no', 'The phone booking test row is still in the sheet. Delete it along with the other May rows?', 'no! the may rows are real. only the test one'),
 ('money', 'yes', 'The sandbox payment mode is still on. Switch to real payments on Saturday at release, not before?', 'yes at release'),
 ('build', 'option', 'Seats can be capped per booking.', 'How many seats can one person book?', 'Cap',
  ['2 (Recommended)|Leaves room for others', '6|The whole garage', 'No limit|Handle it by hand'], 1),
]),
('2026-06-08T08:40', [
 ('chat', 'first workshop was lovely. 5 came', 'That is great to hear. Five of six is a strong first Saturday.'),
 ('plan', 'option', 'A few ideas came out of the first weekend.', 'What do we do this week?', 'This week',
  ['Fix what confused people (Recommended)|Two questions about parking', 'Gift vouchers|You said after June', 'More dates|Open July'], 2),
 ('build', 'yes', 'Add that parking line to the reminder email too?', 'yes both'),
 ('look', 'yes', 'The July dates make the list long. I suggest showing only the next three with a "later dates" link. Preview?', 'preview it'),
 ('wording', 'yes', 'The link would say "Later dates". OK?', 'sure'),
 ('process', 'option', 'Parking and address text is repeated in two places.', 'How should I keep it in one place?', 'Text',
  ['One shared settings file (Recommended)|Change once, both update', 'Leave two copies|Nothing to change', 'A settings page for you|More to build'], 1),
 ('look', 'option', 'The workshop page could use one more picture.', 'Which photo at the top?', 'Photo',
  ['Finished red diamond (Recommended)|The current one', 'Group flying on Saturday|Needs their permission', 'No photo|Plainest'], 2),
 ('plan', 'yes', 'Gift vouchers stay parked until July. Still right?', 'still right'),
 ('build', 'yes', 'A thank you email the day after is possible, but it is one more email. Skip it?', 'skip it'),
]),
('2026-06-19T18:05', [
 ('chat', 'the july dates arent showing. you told me they were up', 'I checked the live page: they are saved but hidden behind the later dates link, which is not opening on phones. That is my miss.'),
 ('plan', 'yes', 'I will fix that link first and leave everything else alone. OK?', 'yes only that'),
 ('build', 'yes', 'There are two ways to fix it.', 'How should later dates appear?', 'Fix',
  ['Just show all dates (Recommended)|No link to break', 'Repair the link|Keeps the short list', 'Separate July page|More to maintain'], 0),
 ('look', 'yes', 'With all dates shown, I would add a small month name above each group. Preview first?', 'yes preview'),
 ('wording', 'yes', 'The month headings would be just "June" and "July". Good?', 'yep good'),
 ('live', 'changed', 'It is Friday evening. Release the fix on Monday?', 'When should the fix go out?', 'Release',
  ['Monday (Recommended)|Your no weekend rule', 'Tuesday|After more testing'], 'no tonight or tmrw, saturday ppl look'),
 ('process', 'yes', 'I will open it on a phone size screen before saying it is fixed. Alright?', 'pls do'),
 ('plan', 'no', 'While I am in there, should I also start the gift vouchers?', 'no. one. thing. at. a. time'),
 ('delete', 'yes', 'The unused "later dates" code can go once all dates show. Remove it?', 'yes remove'),
 ('wording', 'changed', 'Should I add an apology note on the page: "Sorry for any inconvenience caused"?', 'no note. if anything just "July is open"'),
 ('build', 'yes', 'After this, the list will hide past dates on its own. Include that now since it is the same code?', 'ok yes thats same thing'),
 ('plan', 'changed', 'Shall we pick up vouchers on July 1?', 'mid july. ask me once then'),
 ('chat', 'thanks. go fix it', 'On it. I will report after I have seen it on the live page.'),
]),
]


def lines(n, start, events):
    session = str(uuid.uuid5(uuid.NAMESPACE_URL, f'quill/{n}'))
    at, i = dt.datetime.fromisoformat(start), 0

    def line(kind, content, **more):
        nonlocal at, i
        i += 1
        at += dt.timedelta(seconds=40 + (i * 37) % 160)
        role = {'role': kind, 'content': content}
        return {'type': kind, 'uuid': str(uuid.uuid5(uuid.NAMESPACE_URL, f'quill/{n}/{i}')), 'sessionId': session,
                'timestamp': at.isoformat() + '.000Z', 'isSidechain': False, 'message': role, **more}

    def says(s):
        return line('assistant', [{'type': 'text', 'text': s}])

    def types(s):
        return line('user', s, origin={'kind': 'human'})

    for e in events:
        if e[0] == 'chat':
            yield types(e[1])
            yield says(e[2])
        elif len(e) == 4:
            yield says(e[2])
            yield types(e[3])
        else:
            _, cls, before, q, header, opts, answer, *multi = e
            options = [dict(zip(('label', 'description'), o.split('|'))) for o in opts]
            assert cls == {True: 'yes' if answer == 0 else 'option', False: cls}[not isinstance(answer, str)], q
            if not isinstance(answer, str):
                answer = ', '.join(options[a]['label'] for a in (answer if isinstance(answer, list) else [answer]))
            form = [{'question': q, 'header': header, 'options': options, 'multiSelect': bool(multi and multi[0])}]
            call = f'toolu_{n:02d}{i:04d}'
            yield says(before)
            yield line('assistant', [{'type': 'tool_use', 'id': call, 'name': 'AskUserQuestion', 'input': {'questions': form}}])
            yield line('user', [{'type': 'tool_result', 'tool_use_id': call, 'content': 'The user answered the questions.'}],
                       toolUseResult={'questions': form, 'answers': {q: answer}})


def main():
    out = pathlib.Path(__file__).parent / 'chats'
    out.mkdir(exist_ok=True)
    for n, (start, events) in enumerate(SESSIONS, 1):
        text = ''.join(json.dumps(x, separators=(',', ':')) + '\n' for x in lines(n, start, events))
        (out / f'{n:02d}-{start[:10]}.jsonl').write_bytes(text.encode())


if __name__ == '__main__':
    main()
